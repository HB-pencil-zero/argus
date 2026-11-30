#!/usr/bin/env python3
"""Reproducible helicopter cinema pipeline.
Run physics with /usr/bin/python3 make_scene.py --physics using local OpenVDB dependencies.
Build with blender -b -P make_scene.py -- --build
Rebuild everything with @ARGUS_PYTHON@ make_scene.py --pipeline
Render with blender -b out/scene.blend -P make_scene.py -- --render START END
All simulation data resides in TMPDIR, never on shared output storage.
"""

import os, sys, math, json, time, random
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CACHE = Path("@ARGUS_TMP@/case_helicopter_takeoff_r0_m1")
os.environ["TMPDIR"] = str(CACHE)
CACHE.mkdir(parents=True, exist_ok=True)
FPS = 24
N = 240
R = 5.2


def smooth(a, b, t):
    q = max(0, min(1, (t - a) / (b - a)))
    return q * q * q * (10 + q * (-15 + 6 * q))


def flight(t):
    # C2 continuous clearance and departure, with a short airborne settling phase.
    z = (
        0.10 * smooth(1.4, 2.5, t)
        + 1.65 * smooth(2.5, 5.3, t)
        + 8.7 * smooth(6.3, 10.9, t)
    )
    x = -4.8 * smooth(5.5, 9.55, t)
    y = 3.0 * smooth(5.5, 9.55, t)
    return x, y, z


def terrain(x, y):
    import numpy as np

    x = np.asarray(x)
    y = np.asarray(y)
    ridge = 0.70 * np.exp(
        -(((x + 17) / 18) ** 2) - ((y - 24) / 11) ** 2
    ) + 1.1 * np.exp(-(((x - 19) / 22) ** 2) - ((y - 40) / 15) ** 2)
    detail = 0.09 * np.sin(x * 0.43 + y * 0.13) * np.sin(y * 0.37) + 0.035 * np.sin(
        x * 1.7 + y * 0.5
    ) * np.cos(y * 1.8)
    mask = np.clip((np.sqrt(x * x + y * y) - 6.3) / 2.7, 0, 1)
    mask = mask * mask * (3 - 2 * mask)
    return (ridge + detail) * mask - 0.04


class GroundImpactFlow:
    """Face-sampled MAC flow with open pressure boundaries and solid terrain faces."""

    def __init__(self):
        import numpy as np
        import torch

        self.torch = torch
        self.dx = 0.4
        self.origin = np.array([-26.0, -24.0, -0.8], np.float32)
        self.shape = (136, 132, 52)
        axes = [torch.arange(n, device="cuda") for n in self.shape]
        indices = torch.stack(torch.meshgrid(*axes, indexing="ij"), -1).float()
        self.position = indices * self.dx + torch.tensor(self.origin, device="cuda")
        xy = self.position[:, :, 0, :2].cpu().numpy()
        ground = terrain(xy[..., 0], xy[..., 1])
        ground = np.where(np.linalg.norm(xy, axis=-1) < 6.3, 0.07, ground)
        self.ground = torch.tensor(ground, device="cuda")[:, :, None]
        self.fluid = (self.position[..., 2] > self.ground).float()
        self.faces = []
        self.face_position = []
        self.velocity = []
        for axis in range(3):
            face_shape = list(self.shape)
            face_shape[axis] += 1
            face_axes = [torch.arange(n, device="cuda") for n in face_shape]
            face_indices = torch.stack(torch.meshgrid(*face_axes, indexing="ij"), -1).float()
            offset = torch.zeros(3, device="cuda")
            offset[axis] = -0.5
            self.face_position.append((face_indices + offset) * self.dx + torch.tensor(self.origin, device="cuda"))
            mask = torch.zeros(face_shape, device="cuda")
            lower = [slice(None)] * 3
            upper = lower.copy()
            inner = lower.copy()
            lower[axis] = slice(0, -1)
            upper[axis] = slice(1, None)
            inner[axis] = slice(1, -1)
            mask[tuple(inner)] = self.fluid[tuple(lower)] * self.fluid[tuple(upper)]
            for end, cell in [(0, 0), (-1, -1)]:
                boundary = [slice(None)] * 3
                boundary[axis] = end
                mask[tuple(boundary)] = self.fluid.select(axis, cell)
            self.faces.append(mask)
            self.velocity.append(mask * [1.1, 0.45, 0.0][axis])
        self.diagonal = torch.zeros(self.shape, device="cuda")
        for axis, mask in enumerate(self.faces):
            self.diagonal += mask.narrow(axis, 0, self.shape[axis]) + mask.narrow(axis, 1, self.shape[axis])
        self.diagonal = torch.where(self.fluid > 0, self.diagonal, 1.0)
        self.pressure = torch.zeros(self.shape, device="cuda")
        self.records = []

    def centered(self):
        return self.torch.stack([
            (v.narrow(a, 0, self.shape[a]) + v.narrow(a, 1, self.shape[a])) * 0.5
            for a, v in enumerate(self.velocity)
        ], -1)

    def sample(self, field, position, offset=None):
        import torch.nn.functional as functional

        torch = self.torch
        offset = torch.zeros(3, device="cuda") if offset is None else offset
        q = (position - torch.tensor(self.origin, device="cuda")) / self.dx - offset
        size = torch.tensor(field.shape, device="cuda")
        grid = (2.0 * q / (size - 1) - 1.0).flip(-1)[None]
        return functional.grid_sample(field[None, None], grid, mode="bilinear", padding_mode="border", align_corners=True)[0, 0]

    def gradient(self, pressure):
        torch = self.torch
        result = []
        for axis, mask in enumerate(self.faces):
            gradient = torch.zeros_like(mask)
            inner = [slice(None)] * 3
            inner[axis] = slice(1, -1)
            gradient[tuple(inner)] = (pressure.narrow(axis, 1, self.shape[axis] - 1) - pressure.narrow(axis, 0, self.shape[axis] - 1)) / self.dx
            for end, cell, sign in [(0, 0, 1), (-1, -1, -1)]:
                boundary = [slice(None)] * 3
                boundary[axis] = end
                gradient[tuple(boundary)] = pressure.select(axis, cell) * sign / self.dx
            result.append(gradient * mask)
        return result

    def divergence(self, velocity):
        return sum((v.narrow(a, 1, self.shape[a]) - v.narrow(a, 0, self.shape[a])) / self.dx for a, v in enumerate(velocity)) * self.fluid

    def operator(self, pressure):
        # The same discrete divergence and gradient form the symmetric Poisson operator.
        return -self.divergence(self.gradient(pressure)) * self.dx**2

    def project(self):
        torch = self.torch
        before = self.divergence(self.velocity)
        rhs = -before * self.dx**2
        pressure = self.pressure.clone()
        residual = rhs - self.operator(pressure)
        z = residual / self.diagonal
        direction = z.clone()
        rz = (residual * z).sum()
        initial = float(torch.sqrt((before * before).sum() / self.fluid.sum()).item())
        tolerance = max(float(torch.linalg.vector_norm(rhs).item()) * 0.002, 1e-6)
        converged = False
        for iteration in range(600):
            product = self.operator(direction)
            alpha = rz / (direction * product).sum().clamp_min(1e-25)
            pressure += alpha * direction
            residual -= alpha * product
            if iteration % 8 == 7 and float(torch.linalg.vector_norm(residual).item()) <= tolerance:
                converged = True
                break
            z = residual / self.diagonal
            next_rz = (residual * z).sum()
            direction = z + (next_rz / rz.clamp_min(1e-25)) * direction
            rz = next_rz
        self.pressure = pressure * self.fluid
        gradient = self.gradient(self.pressure)
        self.velocity = [(v - g) * mask for v, g, mask in zip(self.velocity, gradient, self.faces)]
        after = float(torch.sqrt((self.divergence(self.velocity)**2).sum() / self.fluid.sum()).item())
        row = {
            "rms_before": initial,
            "rms_after": after,
            "reduction": initial / max(after, 1e-12),
            "pcg_iterations": iteration + 1,
            "converged": converged,
        }
        if initial > 1e-4 and row["reduction"] < 100:
            raise RuntimeError(f"Projection failed its divergence gate: {row}")
        return row

    def advance(self, t, dt):
        torch = self.torch
        centered = self.centered()
        old = self.velocity
        advected = []
        for axis, position in enumerate(self.face_position):
            velocity = torch.stack([self.sample(centered[..., a], position) for a in range(3)], -1)
            midpoint = position - 0.5 * dt * velocity
            middle_velocity = torch.stack([self.sample(centered[..., a], midpoint) for a in range(3)], -1)
            departure = position - dt * middle_velocity
            offset = torch.zeros(3, device="cuda")
            offset[axis] = -0.5
            advected.append(self.sample(old[axis], departure, offset) * self.faces[axis])
        self.velocity = advected
        center = self.centered()
        derivatives = [torch.gradient(center[..., a], spacing=(self.dx,)*3) for a in range(3)]
        omega = torch.stack([derivatives[2][1] - derivatives[1][2], derivatives[0][2] - derivatives[2][0], derivatives[1][0] - derivatives[0][1]], -1)
        magnitude = torch.linalg.vector_norm(omega, dim=-1)
        normal = torch.stack(torch.gradient(magnitude, spacing=(self.dx,)*3), -1)
        normal /= torch.linalg.vector_norm(normal, dim=-1, keepdim=True).clamp_min(1e-5)
        hx, hy, height = flight(t)
        radius = torch.linalg.vector_norm(self.position[..., :2] - torch.tensor([hx, hy], device="cuda"), dim=-1)
        above_ground = self.position[..., 2] - self.ground
        shear = torch.exp(-((radius - 7.5) / 4.0)**4) * torch.exp(-((above_ground - 0.9) / 2.2)**4) * (magnitude > 0.5) * self.fluid
        speed = torch.linalg.vector_norm(center, dim=-1)
        epsilon = 0.055 * speed / 2.0
        confinement = epsilon[..., None] * self.dx * torch.linalg.cross(normal, omega, dim=-1) * shear[..., None]
        impulse = torch.linalg.vector_norm(confinement, dim=-1) * dt
        confinement *= torch.minimum(torch.ones_like(impulse), (0.025 * speed).clamp_min(0.01) / impulse.clamp_min(1e-8))[..., None]
        # Local moving-disk force. Ground outflow and rolling feedback emerge from the solve.
        spool = 0.17 + 0.83 * smooth(0.3, 2.8, t)
        for axis, position in enumerate(self.face_position):
            acceleration = self.sample(confinement[..., axis], position)
            self.velocity[axis] += dt * acceleration
            distance = torch.linalg.vector_norm(position[..., :2] - torch.tensor([hx, hy], device="cuda"), dim=-1)
            disk = torch.exp(-(distance / (R * 0.93))**8) * torch.exp(-((position[..., 2] - height - 3.88) / 0.65)**4)
            if axis == 2:
                angle = torch.atan2(position[..., 1] - hy, position[..., 0] - hx)
                target = -14.0 * spool * (1 + 0.065 * torch.sin(angle * 5) + 0.04 * torch.cos(angle * 9))
                self.velocity[axis] += (target - self.velocity[axis]) * (1 - torch.exp(-dt * 7.0 * disk))
            edge = torch.maximum(torch.abs(position[..., 0] - 1.0) / 27.0, torch.abs(position[..., 1] - 2.0) / 26.0)
            relaxation = ((edge - 0.88) / 0.12).clamp(0, 1)
            self.velocity[axis] += dt * 2.0 * relaxation * ([1.1, 0.45, 0.0][axis] - self.velocity[axis])
            self.velocity[axis] *= self.faces[axis]
        row = self.project()
        annulus = (radius > 5.0) & (radius < 12.0) & (above_ground > 0.15) & (above_ground < 2.8)
        center = self.centered()
        row.update({
            "t": t,
            "dt": dt,
            "annulus_upward_p95": float(torch.quantile(center[..., 2][annulus], 0.95).item()),
            "annulus_curl_p95": float(torch.quantile(magnitude[annulus], 0.95).item()),
            "max_component_m_s": float(center.abs().max().item()),
        })
        self.records.append(row)


def bake_flow(benchmark=False):
    import numpy as np

    solver = GroundImpactFlow()
    directory = CACHE / "flow"
    directory.mkdir(exist_ok=True)
    start = time.time()
    count = 12 if benchmark else N
    for frame in range(1, count + 1):
        t = (frame - 1) / FPS + (2.0 if benchmark else 0.0)
        remaining = 1.0 / FPS
        elapsed = 0.0
        while remaining > 1e-7:
            maximum = max(float(solver.centered().abs().max().item()), 1.0)
            dt = min(remaining, 0.65 * solver.dx / maximum, 0.025)
            solver.advance(t + elapsed, dt)
            elapsed += dt
            remaining -= dt
        if not benchmark:
            np.save(directory / f"velocity_{frame:04d}.npy", solver.centered().cpu().numpy())
        if frame % 12 == 0:
            print("MAC FLOW", frame, "seconds", round(time.time() - start, 2), "projection", solver.records[-1], flush=True)
    report = {
        "solver": "MAC midpoint self-advection, PCG pressure, solid terrain/pad faces, open pressure exterior",
        "shape": solver.shape,
        "origin": solver.origin.tolist(),
        "dx_m": solver.dx,
        "target_roll_diameter_m": 2.0,
        "roll_cells": 5,
        "confinement_k": 0.055,
        "runtime_seconds": time.time() - start,
        "frames": count,
        "steps": solver.records,
    }
    (ROOT / "out" / ("flow_benchmark.json" if benchmark else "flow_metrics.json")).write_text(json.dumps(report, indent=2))
    if not benchmark:
        (directory / "metadata.json").write_text(json.dumps(report))


if "--flow" in sys.argv or "--flow-benchmark" in sys.argv:
    bake_flow("--flow-benchmark" in sys.argv)
    sys.exit(0)


def physics():
    import numpy as np, pyopenvdb as vdb

    rng = np.random.default_rng(81027)
    start = time.time()
    (CACHE / "dust").mkdir(exist_ok=True)
    # Stable, heterogeneous finite sediment reservoirs, measured in model kg.
    nsrc = 18500
    src = rng.uniform([-21, -17], [23, 24], (nsrc, 2)).astype("f")
    rad = np.linalg.norm(src, axis=1)
    src = src[(rad > 6.4) & (rad < 23)]
    reservoir = (0.0005 + 0.003 * rng.random(len(src))) * (
        1 + 0.5 * np.sin(src[:, 0] * 0.8) * np.cos(src[:, 1] * 0.5)
    )
    # Patchy exposed soil supplies unequal mass around the impact front.
    availability = np.clip(0.50 + 0.30 * np.sin(src[:, 0] * 0.65 + src[:, 1] * 0.24) + 0.25 * np.cos(src[:, 1] * 0.83) + 0.22 * np.sin(src[:, 0] * 1.71 - src[:, 1] * 0.49), 0.06, 1.0)
    reservoir *= availability
    initial = float(reservoir.sum())
    emitted = 0.0
    settled = 0.0
    lost = 0.0
    cap = 110000
    p = np.zeros((cap, 3), np.float32)
    v = p.copy()
    mass = np.zeros(cap, np.float32)
    age = mass.copy()
    alive = np.zeros(cap, bool)
    drag_tau = np.full(cap, 0.14, np.float32)
    settling_acceleration = np.full(cap, 0.68, np.float32)
    roots = rng.uniform([-16, -15], [18, 20], (4400, 2)).astype("f")
    roots = roots[np.linalg.norm(roots, axis=1) > 6.25]
    # Foreground bank has its own rooted blades, all driven by this field.
    near = rng.uniform([-10, -15], [-3, -8], (900, 2)).astype("f")
    roots = np.concatenate([roots, near])
    bend = np.zeros_like(roots)
    bv = bend.copy()
    history = []
    stats = []
    np.save(CACHE / "grass_roots.npy", roots)
    leaf_probability = np.exp(-((src[:, 1] + 5) / 9)**2) * np.exp(-((np.linalg.norm(src, axis=1) - 8.5) / 3.5)**2)
    leafroots = src[rng.choice(len(src), 260, replace=False, p=leaf_probability / leaf_probability.sum())]
    lp = np.column_stack(
        [leafroots, terrain(leafroots[:, 0], leafroots[:, 1]) + 0.04]
    ).astype("f")
    lv = np.zeros_like(lp)
    lh = []
    phase = rng.uniform(0, 6.28, 260)
    # Preserve the seeded stream while release is now determined by wall shear.
    rng.uniform(1.5, 4.2, 260)
    released = np.zeros(260, bool)
    leaf_available = np.full(260, 0.0002)
    leaf_released_mass = 0.0
    leaf_angles = np.column_stack([np.zeros(260), np.zeros(260), phase]).astype('f')
    angle_history = []
    integration_substeps = 16
    dt = 1 / (FPS * integration_substeps)
    dx = 0.26
    origin = np.array([-25, -20, -0.26], np.float32)
    shape = (202, 190, 51)
    density = np.zeros(shape, np.float32)

    flow_metadata = json.loads((CACHE / "flow" / "metadata.json").read_text())
    flow_origin = np.array(flow_metadata["origin"], np.float32)
    flow_dx = flow_metadata["dx_m"]
    current_flow = None

    def floor_height(pos):
        ground = terrain(pos[:, 0], pos[:, 1])
        return np.where(np.linalg.norm(pos[:, :2], axis=1) < 6.3, 0.07, ground)

    def airflow(pos, t, canopy=False):
        # Trilinear sampling of the evolved, projected field. The roughness-layer
        # sample estimates unresolved wall shear for release and rooted foliage.
        query = np.asarray(pos, dtype=np.float32).copy()
        if canopy:
            query[:, 2] = np.maximum(query[:, 2], floor_height(query) + 0.40)
        q = (query - flow_origin) / flow_dx
        shape_flow = np.array(current_flow.shape[:3])
        q = np.clip(q, 0, shape_flow - 1.0001)
        index = np.floor(q).astype(np.int32)
        fraction = q - index
        result = np.zeros((len(query), 3), np.float32)
        for ax in (0, 1):
            for ay in (0, 1):
                for az in (0, 1):
                    offset = np.array([ax, ay, az])
                    cell = index + offset
                    weight = np.prod(np.where(offset, fraction, 1 - fraction), axis=1)
                    result += current_flow[tuple(cell.T)] * weight[:, None]
        return result

    gpos = np.column_stack([roots, terrain(roots[:, 0], roots[:, 1]) + 0.22])
    sp = np.column_stack([src, terrain(src[:, 0], src[:, 1]) + 0.08])
    for frame in range(1, N + 1):
        current_flow = np.load(CACHE / "flow" / f"velocity_{frame:04d}.npy")
        for sub in range(integration_substeps):
            t = (frame - 1) / FPS + sub * dt
            sv = airflow(sp, t, canopy=True)
            speed = np.linalg.norm(sv[:, :2], axis=1)
            rate = 0.9 * reservoir * np.maximum((speed / 3.4) ** 2 - 1, 0)
            dm = np.minimum(reservoir, rate * dt)
            # Stratified packet sampling, no density keyframes or reseeding airborne mass.
            prob = np.minimum(dm / 0.00010, 1)
            ids = np.flatnonzero(rng.random(len(src)) < prob)
            free = np.flatnonzero(~alive)[: len(ids)]
            ids = ids[: len(free)]
            if len(free):
                p[free, :2] = src[ids] + rng.normal(0, 0.10, (len(ids), 2))
                p[free, 2] = terrain(p[free, 0], p[free, 1]) + 0.055
                v[free] = sv[ids] * 0.22
                v[free, 2] = np.maximum(sv[ids, 2], 0) * 0.6 + 0.15
                grain = rng.random(len(free))
                drag_tau[free] = 0.045 + 0.13 * grain
                settling_acceleration[free] = 0.25 + 0.80 * grain
                mass[free] = np.minimum(reservoir[ids], 0.00010)
                reservoir[ids] -= mass[free]
                age[free] = 0
                alive[free] = True
                emitted += float(mass[free].sum())
            ids = np.flatnonzero(alive)
            if len(ids):
                wind = airflow(p[ids] + 0.5 * dt * v[ids], t, canopy=True)
                v[ids] += (wind - v[ids]) * (1 - np.exp(-dt / drag_tau[ids, None]))
                v[ids, 2] -= settling_acceleration[ids] * dt
                p[ids] += v[ids] * dt
                age[ids] += dt
                floor = floor_height(p[ids]) + 0.012
                hit = p[ids, 2] < floor
                p[ids[hit], 2] = floor[hit]
                v[ids[hit], 2] = np.abs(v[ids[hit], 2]) * 0.28
                deposited = (
                    hit & (age[ids] > 1.3) & (np.linalg.norm(wind[:, :2], axis=1) < 3.4)
                )
                settled += float(mass[ids[deposited]].sum())
                alive[ids[deposited]] = False
                outside = (
                    (p[ids, 0] < -25)
                    | (p[ids, 0] > 27)
                    | (p[ids, 1] < -20)
                    | (p[ids, 1] > 29)
                    | (p[ids, 2] > 12.5)
                )
                outside &= ~deposited
                lost += float(mass[ids[outside]].sum())
                alive[ids[outside]] = False
            gv = airflow(gpos, t, canopy=True)[:, :2]
            target = np.tanh(gv / 6.0) * 0.90
            response = np.clip(0.8 / np.maximum(np.linalg.norm(gv, axis=1), 0.8), 0.18, 0.65)
            bv += ((target - bend) / response[:, None]**2 - 1.5 * bv / response[:, None]) * dt
            bend += bv * dt
            lw = airflow(lp + 0.5 * dt * lv, t, canopy=True)
            newly_released = (~released) & (np.linalg.norm(lw[:, :2], axis=1) > 3.5) & (leaf_available > 0)
            released |= newly_released
            leaf_released_mass += float(leaf_available[newly_released].sum())
            leaf_available[newly_released] = 0
            active = released
            tau = np.clip(2.0 / np.maximum(np.linalg.norm(lw, axis=1), 1.0), 0.16, 0.65)
            lv[active] += (lw[active] - lv[active]) * (1 - np.exp(-dt / tau[active, None]))
            # Thin plates expose greater drag area to vertical settling. Use
            # anisotropic relaxation with Earth gravity, sharing the same flow.
            vertical_tau = tau[active] * 0.10
            terminal_vertical = lw[active, 2] - 9.81 * vertical_tau
            lv[active, 2] = terminal_vertical + (lv[active, 2] - terminal_vertical) * np.exp(-dt / vertical_tau)
            lp[active] += lv[active] * dt
            fl = floor_height(lp) + 0.035
            hits = lp[:, 2] < fl
            lp[hits, 2] = fl[hits]
            lv[hits, 2] = np.abs(lv[hits, 2]) * 0.3
            shear = (airflow(lp + [0, 0, 0.20], t) - airflow(lp, t)) / 0.20
            leaf_angles[active, 0] += np.clip(shear[active, 1], -14, 14) * 0.35 * dt
            leaf_angles[active, 1] = -np.arctan2(lv[active, 2], np.linalg.norm(lv[active, :2], axis=1) + 1e-4)
            leaf_angles[active, 2] = np.arctan2(lv[active, 1], lv[active, 0])
        history.append(bend.copy())
        lh.append(lp.copy())
        angle_history.append(leaf_angles.copy())
        ids = np.flatnonzero(alive)
        density.fill(0)
        if len(ids):
            q = (p[ids] - origin) / dx
            ijk = np.floor(q).astype("i")
            f = q - ijk
            for ax in (0, 1):
                for ay in (0, 1):
                    for az in (0, 1):
                        offs = np.array([ax, ay, az])
                        ii = ijk + offs
                        valid = np.all((ii >= 0) & (ii < shape), axis=1)
                        w = (
                            np.prod(np.where(offs, f, 1 - f), axis=1)
                            * mass[ids]
                            / (dx**3)
                        )
                        np.add.at(density, tuple(ii[valid].T), w[valid])
        grid = vdb.FloatGrid()
        grid.name = "density"
        grid.copyFromArray(density)
        grid.transform = vdb.createLinearTransform(voxelSize=dx)
        grid.transform.translate(tuple(float(x) for x in origin))
        grid.gridClass = vdb.GridClass.FOG_VOLUME
        # Reconstruct cell-centered velocity at the density transform, including
        # a halo around occupied cells for subframe volume deformation blur.
        support = density > 0
        for halo in range(2):
            expanded = support.copy()
            for axis in range(3):
                lo = [slice(None)] * 3
                hi = lo.copy()
                lo[axis] = slice(0, -1)
                hi[axis] = slice(1, None)
                expanded[tuple(lo)] |= support[tuple(hi)]
                expanded[tuple(hi)] |= support[tuple(lo)]
            support = expanded
        cells = np.argwhere(support)
        velocity_array = np.zeros(shape + (3,), np.float32)
        if len(cells):
            velocity_array[tuple(cells.T)] = airflow(origin + cells * dx, (frame - 1) / FPS)
        velocity_grid = vdb.Vec3SGrid()
        velocity_grid.name = "velocity"
        velocity_grid.copyFromArray(velocity_array)
        velocity_grid.transform = grid.transform
        velocity_grid.vectorType = vdb.VectorType.CONTRAVARIANT_RELATIVE
        vdb.write(str(CACHE / "dust" / f"dust_{frame:04d}.vdb"), grids=[grid, velocity_grid])
        if frame in [48, 96, 144] or 90 <= frame <= 96:
            np.save(CACHE / f"density_slice_{frame:04d}.npy", density[:, int(round(-origin[1] / dx)), :])
        positive_columns = (density[:, :, 3:].sum(axis=1) * dx)
        positive_columns = positive_columns[positive_columns > 0.0001]
        column_p75 = float(np.quantile(positive_columns, 0.75)) if len(positive_columns) else 0
        cloud = float(mass[alive].sum())
        gm = float(density.sum() * dx**3)
        quant = (
            np.quantile(p[alive, 2], [0.1, 0.5, 0.9]).tolist()
            if alive.any()
            else [0] * 3
        )
        rr = np.linalg.norm(p[alive, :2], axis=1)
        front = float(np.quantile(rr, 0.7)) if len(rr) else 0
        stats.append(
            {
                "frame": frame,
                "particles": len(ids),
                "airborne_kg": cloud,
                "grid_kg": gm,
                "mass_transfer_relative_error": abs(gm - cloud) / max(cloud, 1e-7),
                "radial_q70_m": front,
                "height_quantiles_m": quant,
                "reservoir_kg": float(reservoir.sum()),
                "emitted_kg": emitted,
                "settled_kg": settled,
                "escaped_kg": lost,
                "released_fragments": int(released.sum()),
                "fragment_reservoir_kg": float(leaf_available.sum()),
                "fragment_released_kg": leaf_released_mass,
                "roll_column_density_p75": column_p75,
                "balance_error_kg": initial
                - float(reservoir.sum())
                - cloud
                - settled
                - lost,
            }
        )
        if frame % 20 == 0:
            print(
                "PHYSICS",
                frame,
                "particles",
                len(ids),
                "mass",
                round(cloud, 3),
                "seconds",
                round(time.time() - start),
                flush=True,
            )
    np.save(CACHE / "grass_bend.npy", np.array(history))
    np.save(CACHE / "leaves.npy", np.array(lh))
    np.save(CACHE / "leaf_angles.npy", np.array(angle_history))
    (ROOT / "out" / "physics_metrics.json").write_text(
        json.dumps(
            {
                "seed": 81027,
                "dt_seconds": dt,
                "substeps": integration_substeps,
                "voxel_m": dx,
                "grain_drag_response_range_s": [0.045, 0.175],
                "grain_settling_acceleration_range_m_s2": [0.25, 1.05],
                "airflow": "Evolved MAC field with PCG projection, sampled by sediment, fragments and grass",
                "fragment_tau_range_s": [0.16, 0.65],
                "fragment_vertical_drag_ratio": 0.10,
                "fragment_gravity_m_s2": 9.81,
                "export_grids": ["density", "velocity"],
                "spring_response_range_s": [0.18, 0.65],
                "max_projected_velocity_m_s": max(row["max_component_m_s"] for row in flow_metadata["steps"]),
                "CFL_displacement_voxels": max(row["max_component_m_s"] for row in flow_metadata["steps"]) * dt / flow_dx,
                "initial_reservoir_kg": initial,
                "runtime_seconds": time.time() - start,
                "frames": stats,
            },
            indent=2,
        )
    )
    (CACHE / "physics.done").write_text("complete")
    return


if "--physics" in sys.argv:
    physics()
    sys.exit(0)


def diagnostic_report():
    import cv2
    import numpy as np

    output = ROOT / "out" / "flow_diagnostics"
    output.mkdir(exist_ok=True)
    for frame in [48, 96, 144]:
        density = np.load(CACHE / f"density_slice_{frame:04d}.npy")
        velocity = np.load(CACHE / "flow" / f"velocity_{frame:04d}.npy")
        image = np.full((350, 1100, 3), (22, 20, 18), np.uint8)
        for ix in range(density.shape[0]):
            for iz in range(25):
                x, z = -25 + ix * 0.26, -0.26 + iz * 0.26
                px, py = int((x + 24) * 22), int(305 - z * 44)
                if 0 <= px < 1100 and 30 <= py < 310:
                    value = np.clip(density[ix, iz] * 1400, 0, 230)
                    cv2.rectangle(image, (px, py), (px + 6, py - 11), (int(value * 0.4) + 22, int(value * 0.75) + 20, int(value) + 18), -1)
        for ix in range(6, 128, 3):
            for iz in range(3, 17, 2):
                x, z = -26 + ix * 0.4, -0.8 + iz * 0.4
                px, py = int((x + 24) * 22), int(305 - z * 44)
                wind = velocity[ix, 60, iz]
                end = (int(px + wind[0] * 4), int(py - wind[2] * 8))
                color = (65, 180, 255) if wind[2] >= 0.3 else (200, 185, 80)
                cv2.arrowedLine(image, (px, py), end, color, 1, cv2.LINE_AA, tipLength=0.25)
        cv2.line(image, (0, 305), (1100, 305), (120, 120, 120), 1)
        cv2.putText(image, f"Frame {frame} | center plane y=0 m | measured density and projected MAC velocity", (15, 23), cv2.FONT_HERSHEY_SIMPLEX, 0.57, (240, 240, 240), 1, cv2.LINE_AA)
        cv2.putText(image, "x -24 to +26 m     height 0 to 6 m     warm arrows show upward recirculation", (15, 335), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1, cv2.LINE_AA)
        cv2.imwrite(str(output / f"slice_arrows_{frame:04d}.png"), image)
    flow = json.loads((ROOT / "out" / "flow_metrics.json").read_text())
    sediment = json.loads((ROOT / "out" / "physics_metrics.json").read_text())
    leaves = np.load(CACHE / "leaves.npy")
    correlations = []
    for frame in range(90, 96):
        first = np.load(CACHE / "flow" / f"velocity_{frame:04d}.npy")[:, 60]
        second = np.load(CACHE / "flow" / f"velocity_{frame + 1:04d}.npy")[:, 60]
        correlations.append(float(np.corrcoef(first.ravel(), second.ravel())[0, 1]))
    velocity = np.load(CACHE / "flow" / "velocity_0096.npy")
    curl = np.gradient(velocity[:, 60, :, 0], 0.4, axis=1) - np.gradient(velocity[:, 60, :, 2], 0.4, axis=0)
    x = np.arange(velocity.shape[0]) * 0.4 - 26
    z = np.arange(velocity.shape[2]) * 0.4 - 0.8
    region = (x[:, None] > 5) & (x[:, None] < 18) & (z[None] > 0.5) & (z[None] < 4)
    magnitude = np.abs(curl) * region
    count, labels, components, centers = cv2.connectedComponentsWithStats((magnitude > 0.3 * magnitude.max()).astype(np.uint8))
    component = components[1:][np.argmax(components[1:, cv2.CC_STAT_AREA])]
    report = {
        "flow_runtime_s": flow["runtime_seconds"],
        "sediment_runtime_s": sediment["runtime_seconds"],
        "projection_minimum_reduction": min(row["reduction"] for row in flow["steps"]),
        "maximum_post_step_CFL": max(row["max_component_m_s"] * row["dt"] / flow["dx_m"] for row in flow["steps"]),
        "six_frame_velocity_correlations": correlations,
        "curl_region_vertical_cells": int(component[cv2.CC_STAT_WIDTH]),
        "curl_region_horizontal_cells": int(component[cv2.CC_STAT_HEIGHT]),
        "mass_balance_max_error_kg": max(abs(row["balance_error_kg"]) for row in sediment["frames"]),
        "grid_mass_max_relative_error": max(row["mass_transfer_relative_error"] for row in sediment["frames"]),
        "fragment_max_world_z_m": float(leaves[:, :, 2].max()),
        "fragment_max_horizontal_travel_m": float(np.linalg.norm(leaves[-1, :, :2] - leaves[0, :, :2], axis=1).max()),
        "released_fragments": sediment["frames"][-1]["released_fragments"],
        "fragment_reservoir_balance_kg": sediment["frames"][-1]["fragment_reservoir_kg"] + sediment["frames"][-1]["fragment_released_kg"],
        "VDB_count": len(list((CACHE / "dust").glob("*.vdb"))),
    }
    (output / "physics_delta.json").write_text(json.dumps(report, indent=2))
    return report


if "--diagnostics" in sys.argv:
    print(json.dumps(diagnostic_report(), indent=2))
    sys.exit(0)


def run_pipeline(rebuild=True, render_sequence=True):
    """Bake, build, render on four GPUs, encode, and validate every deliverable."""
    import subprocess

    blender = "@ARGUS_BLENDER@"
    output = ROOT / "out"
    (output / "frames").mkdir(parents=True, exist_ok=True)
    (output / "preview").mkdir(exist_ok=True)
    environment = os.environ.copy()
    local_dependencies = ROOT / ".deps" / "extracted" / "usr" / "lib"
    environment["LD_LIBRARY_PATH"] = str(local_dependencies / "x86_64-linux-gnu")
    environment["PYTHONPATH"] = str(local_dependencies / "python3" / "dist-packages")
    environment["OPENBLAS_NUM_THREADS"] = "1"
    if rebuild:
        with (output / "flow.log").open("w") as log:
            subprocess.run(["@ARGUS_PYTHON@", str(ROOT / "make_scene.py"), "--flow"], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, check=True)
        (CACHE / "physics.done").unlink(missing_ok=True)
        with (output / "physics.log").open("w") as log:
            subprocess.run(
                ["/usr/bin/python3", str(ROOT / "make_scene.py"), "--physics"],
                cwd=ROOT,
                env=environment,
                stdout=log,
                stderr=subprocess.STDOUT,
                check=True,
            )
        with (output / "build.log").open("w") as log:
            subprocess.run(
                [
                    blender,
                    "-b",
                    "-t",
                    "6",
                    "-P",
                    str(ROOT / "make_scene.py"),
                    "--",
                    "--build",
                ],
                cwd=ROOT,
                stdout=log,
                stderr=subprocess.STDOUT,
                check=True,
            )
    diagnostic_report()
    if render_sequence:
        workers = []
        logs = []
        render_devices = os.environ.get("ARGUS_RENDER_GPUS", "0,1,2,3").split(",")
        if len(render_devices) != 4:
            raise ValueError("ARGUS_RENDER_GPUS requires four worker device entries")
        for gpu_index, first, last in [
            (0, 1, 60),
            (1, 61, 120),
            (2, 121, 180),
            (3, 181, 240),
        ]:
            gpu_environment = os.environ.copy()
            gpu_environment["CUDA_VISIBLE_DEVICES"] = render_devices[gpu_index]
            log = (output / f"render_worker_{gpu_index}.log").open("w")
            logs.append(log)
            workers.append(
                subprocess.Popen(
                    [
                        blender,
                        "-b",
                        str(output / "scene.blend"),
                        "-t",
                        "6",
                        "-P",
                        str(ROOT / "make_scene.py"),
                        "--",
                        "--render",
                        str(first),
                        str(last),
                    ],
                    cwd=ROOT,
                    env=gpu_environment,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                )
            )
        statuses = [worker.wait() for worker in workers]
        for log in logs:
            log.close()
        for index, status in enumerate(statuses):
            if status:
                retry_environment = os.environ.copy()
                retry_environment["CUDA_VISIBLE_DEVICES"] = "0"
                with (output / f"render_retry_{index}.log").open("w") as log:
                    subprocess.run([blender, "-b", str(output / "scene.blend"), "-t", "6", "-P", str(ROOT / "make_scene.py"), "--", "--render", str(index * 60 + 1), str((index + 1) * 60)], cwd=ROOT, env=retry_environment, stdout=log, stderr=subprocess.STDOUT, check=True)
    for frame in range(1, 241):
        path = output / "frames" / f"{frame:04d}.png"
        if not path.is_file():
            raise RuntimeError(f"Missing output frame {frame}")
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-framerate",
            "24",
            "-start_number",
            "1",
            "-i",
            str(output / "frames" / "%04d.png"),
            "-frames:v",
            "240",
            "-c:v",
            "libx264",
            "-crf",
            "18",
            "-preset",
            "slow",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(output / "video.mp4"),
        ],
        check=True,
    )
    subprocess.run(
        [
            "@ARGUS_PYTHON@",
            str(ROOT / "lookdev_inspect.py"),
            str(output / "frames"),
            "--out",
            str(output / "preview"),
        ],
        check=True,
    )
    import cv2
    import numpy as np

    previous = None
    differences = []
    for frame in range(1, N + 1):
        image = cv2.imread(str(output / "frames" / f"{frame:04d}.png"))
        if image is None or image.shape != (720, 1280, 3):
            raise RuntimeError(f"Invalid delivery image {frame}")
        if previous is not None:
            differences.append(float(np.abs(image.astype(np.float32) - previous).mean()))
        previous = image.astype(np.float32)
    capture = cv2.VideoCapture(str(output / "video.mp4"))
    decoded = 0
    while True:
        success, image = capture.read()
        if not success:
            break
        if image.shape != (720, 1280, 3):
            raise RuntimeError("Incorrect video dimensions")
        decoded += 1
    capture.release()
    if decoded != N:
        raise RuntimeError(f"Video decoded {decoded} frames")
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name,pix_fmt,width,height,r_frame_rate,nb_frames,duration", "-of", "json", str(output / "video.mp4")], capture_output=True, text=True, check=True)
    report = {
        "decoded_png_frames": N,
        "decoded_video_frames": decoded,
        "minimum_consecutive_frame_mean_difference": min(differences),
        "video": json.loads(probe.stdout),
        "cache_directory": str(CACHE),
        "verification_epoch": time.time(),
    }
    (output / "delivery_check.json").write_text(json.dumps(report, indent=2))
    print("Pipeline complete. All caches remain in", CACHE, "Verified frames", decoded)


if "--pipeline" in sys.argv or "--deliver" in sys.argv or "--encode" in sys.argv:
    run_pipeline(rebuild="--pipeline" in sys.argv, render_sequence="--encode" not in sys.argv)
    sys.exit(0)

import bpy
import numpy as np
from mathutils import Vector


def mesh(name, verts, faces, mat=None, parent=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    if mat:
        me.materials.append(mat)
    if parent:
        ob.parent = parent
    return ob


def material(name, color, rough=0.4, metal=0):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*color, 1)
    m.use_nodes = True
    p = m.node_tree.nodes.get("Principled BSDF")
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Roughness"].default_value = rough
    p.inputs["Metallic"].default_value = metal
    return m


def bevel(ob, amount=0.03):
    m = ob.modifiers.new("Machined rounded edges", "BEVEL")
    m.width = amount
    m.segments = 3
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob


def cube(name, loc, scale, mat, parent=None, bev=0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.name = name
    o.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    o.data.materials.append(mat)
    if parent:
        o.parent = parent
    if bev:
        bevel(o, bev)
    return o


def uv(name, loc, scale, mat, parent=None, segments=32, rings=16):
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=segments, ring_count=rings, location=loc
    )
    o = bpy.context.object
    o.name = name
    o.scale = scale
    o.data.materials.append(mat)
    if parent:
        o.parent = parent
    for p in o.data.polygons:
        p.use_smooth = True
    return o


def rod(name, a, b, r, mat, parent=None, vertices=12, r2=None):
    a = Vector(a)
    b = Vector(b)
    d = b - a
    bpy.ops.mesh.primitive_cone_add(
        vertices=vertices,
        radius1=r,
        radius2=r if r2 is None else r2,
        depth=d.length,
        location=(a + b) / 2,
    )
    o = bpy.context.object
    o.name = name
    o.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    o.data.materials.append(mat)
    if parent:
        o.parent = parent
    for f in o.data.polygons:
        f.use_smooth = True
    return o


def curve(name, coords, r, mat, parent=None):
    c = bpy.data.curves.new(name, "CURVE")
    c.dimensions = "3D"
    c.bevel_depth = r
    c.bevel_resolution = 3
    s = c.splines.new("POLY")
    s.points.add(len(coords) - 1)
    for p, v in zip(s.points, coords):
        p.co = (*v, 1)
    ob = bpy.data.objects.new(name, c)
    bpy.context.collection.objects.link(ob)
    c.materials.append(mat)
    if parent:
        ob.parent = parent
    return ob


def text(name, body, loc, size, mat, parent, rot=(math.pi / 2, 0, 0)):
    c = bpy.data.curves.new(name, "FONT")
    c.body = body
    c.size = size
    c.align_x = "CENTER"
    c.extrude = 0.0007
    c.space_character = 1.12
    o = bpy.data.objects.new(name, c)
    bpy.context.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = rot
    c.materials.append(mat)
    o.parent = parent
    return o


def noise_surface(mat, scale=8, strength=0.12, distance=0.04, rough=(0.4, 0.65)):
    nt = mat.node_tree
    p = nt.nodes.get("Principled BSDF")
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = 3
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["Object"], n.inputs["Vector"])
    b = nt.nodes.new("ShaderNodeBump")
    b.inputs["Strength"].default_value = strength
    b.inputs["Distance"].default_value = distance
    nt.links.new(n.outputs["Fac"], b.inputs["Height"])
    nt.links.new(b.outputs["Normal"], p.inputs["Normal"])
    r = nt.nodes.new("ShaderNodeMapRange")
    r.inputs["To Min"].default_value = rough[0]
    r.inputs["To Max"].default_value = rough[1]
    nt.links.new(n.outputs["Fac"], r.inputs["Value"])
    nt.links.new(r.outputs["Result"], p.inputs["Roughness"])


def build():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    rng = random.Random(71)
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.cycles.device = "GPU"
    s.cycles.samples = 64
    s.cycles.use_denoising = True
    s.cycles.denoiser = "OPTIX"
    s.cycles.max_bounces = 10
    s.cycles.diffuse_bounces = 4
    s.cycles.glossy_bounces = 5
    s.cycles.transmission_bounces = 8
    s.cycles.volume_bounces = 2
    s.cycles.transparent_max_bounces = 32
    s.cycles.volume_step_rate = 0.8
    s.render.resolution_x = 1280
    s.render.resolution_y = 720
    s.render.resolution_percentage = 100
    s.render.fps = 24
    s.frame_start = 1
    s.frame_end = 240
    s.render.image_settings.file_format = "PNG"
    s.render.image_settings.color_mode = "RGB"
    s.render.film_transparent = False
    s.render.use_motion_blur = True
    s.render.motion_blur_shutter = 0.5
    s.view_settings.view_transform = "AgX"
    s.view_settings.look = "AgX - Medium High Contrast"
    s.view_settings.exposure = 0
    # Calibrated warm directional sunlight against cool environment illumination.
    world = bpy.data.worlds.new("Cool open sky")
    world.use_nodes = True
    s.world = world
    nt = world.node_tree
    bg = nt.nodes.get("Background")
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "NISHITA"
    sky.sun_disc = False
    sky.sun_elevation = math.radians(7)
    sky.sun_rotation = math.radians(135)
    sky.altitude = 0.1
    sky.air_density = 1.1
    bg.inputs["Strength"].default_value = 0.20
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    # The provided interior HDR is audited, packed and reserved for physically subtle glazing reflection fill.
    hdri = bpy.data.images.load(
        "@ARGUS_ASSETS@/sink/blinds_4k.hdr"
    )
    hdri.pack()
    bpy.ops.object.light_add(type="SUN", location=(-30, 40, 30))
    sun = bpy.context.object
    sun.name = "7 degree amber sun"
    direction = Vector(
        (
            -math.cos(math.radians(135)) * math.cos(math.radians(7)),
            -math.sin(math.radians(135)) * math.cos(math.radians(7)),
            -math.sin(math.radians(7)),
        )
    )
    sun.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    sun.data.energy = 2.7
    sun.data.angle = math.radians(0.65)
    sun.data.color = (1, 0.76, 0.52)
    # Materials, all values in metre-scale object space.
    red = material("Rescue enamel", (0.53, 0.013, 0.018), 0.29, 0.12)
    white = material("Ivory enamel", (0.79, 0.83, 0.81), 0.3, 0.12)
    dark = material("Graphite rubber", (0.015, 0.023, 0.025), 0.48)
    metal = material("Anodized titanium", (0.25, 0.29, 0.31), 0.24, 0.82)
    black = material("Interior charcoal", (0.024, 0.034, 0.04), 0.53)
    seat = material("Seat woven slate", (0.07, 0.095, 0.105), 0.72)
    mark = material("Warm reflective lettering", (0.91, 0.93, 0.88), 0.36)
    yellow = material("Caution ochre", (0.9, 0.49, 0.055), 0.39)
    glass = material("Laminated cockpit glazing", (0.91, 0.96, 0.98), 0.045)
    gp = glass.node_tree.nodes.get("Principled BSDF")
    gp.inputs["Transmission Weight"].default_value = 1
    gp.inputs["IOR"].default_value = 1.5
    for ma in [red, white]:
        p = ma.node_tree.nodes.get("Principled BSDF")
        p.inputs["Coat Weight"].default_value = 0.32
        p.inputs["Coat Roughness"].default_value = 0.18
        noise_surface(ma, 16, 0.10, 0.00025, (0.25, 0.34))
    pad = material("Weathered aeromedical concrete", (0.24, 0.255, 0.235), 0.8)
    noise_surface(pad, 28, 0.28, 0.022, (0.65, 0.91))
    soil = material("Exposed clay and sparse moss", (0.11, 0.14, 0.055), 0.88)
    noise_surface(soil, 2.2, 0.35, 0.065, (0.76, 0.96))
    # Multiscale soil coloring has one continuous global object coordinate.
    pn = soil.node_tree
    pr = pn.nodes.get("Principled BSDF")
    no = pn.nodes.new("ShaderNodeTexNoise")
    no.inputs["Scale"].default_value = 0.28
    no.inputs["Detail"].default_value = 5
    ram = pn.nodes.new("ShaderNodeValToRGB")
    ram.color_ramp.elements[0].color = (0.047, 0.06, 0.019, 1)
    ram.color_ramp.elements[1].color = (0.21, 0.23, 0.093, 1)
    pn.links.new(no.outputs["Fac"], ram.inputs[0])
    pn.links.new(ram.outputs[0], pr.inputs["Base Color"])
    grassm = []
    for i, c in enumerate(
        [
            (0.10, 0.18, 0.032),
            (0.17, 0.25, 0.045),
            (0.27, 0.28, 0.074),
            (0.36, 0.30, 0.12),
            (0.08, 0.125, 0.019),
        ]
    ):
        m = material("Meadow species " + str(i), c, 0.65)
        p = m.node_tree.nodes.get("Principled BSDF")
        p.inputs["Subsurface Weight"].default_value = 0.08
        p.inputs["Subsurface Radius"].default_value = (0.25, 0.5, 0.15)
        grassm.append(m)
    # Continuous terrain, true pad and organic aggregate contact band.
    verts = []
    faces = []
    nx = 150
    ny = 170
    for j in range(ny):
        y = -40 + j * 140 / (ny - 1)
        for i in range(nx):
            x = -80 + i * 160 / (nx - 1)
            verts.append((x, y, float(terrain(x, y))))
    for j in range(ny - 1):
        for i in range(nx - 1):
            a = j * nx + i
            faces.append((a, a + 1, a + nx + 1, a + nx))
    land = mesh("Continuous meadow landform", verts, faces, soil)
    for p in land.data.polygons:
        p.use_smooth = True
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=160, radius=6.3, depth=0.16, location=(0, 0, -0.01)
    )
    padob = bpy.context.object
    padob.name = "12.6 metre concrete pad"
    padob.data.materials.append(pad)
    bevel(padob, 0.07)
    paint = material("Scuffed landing marking", (0.75, 0.77, 0.63), 0.83)
    noise_surface(paint, 42, 0.22, 0.009, (0.68, 0.9))
    # Annulus with seams and an H. Facing the approach camera.
    vv = []
    ff = []
    for i in range(192):
        a = i * 2 * math.pi / 192
        for r in [4.78, 4.96]:
            vv.append((r * math.cos(a), r * math.sin(a), 0.073))
    for i in range(192):
        a = 2 * i
        b = 2 * ((i + 1) % 192)
        ff.append((a, b, b + 1, a + 1))
    mesh("Painted approach circle", vv, ff, paint)
    for loc, sc in [
        ((-1.0, 0, 0.075), (0.28, 2.9, 0.004)),
        ((1, 0, 0.075), (0.28, 2.9, 0.004)),
        ((0, 0, 0.076), (2.1, 0.28, 0.004)),
    ]:
        cube("H pad marking", loc, sc, paint)
    for x in [-3, 0, 3]:
        curve(
            "Expansion joint",
            [
                (x, -math.sqrt(6.2**2 - x * x), 0.073),
                (x, math.sqrt(6.2**2 - x * x), 0.073),
            ],
            0.008,
            dark,
        )
    rockm = material("Pad edge aggregate", (0.22, 0.24, 0.18), 0.87)
    for i in range(260):
        a = rng.random() * 6.28
        r = rng.uniform(6.18, 7.4)
        x = r * math.cos(a)
        y = r * math.sin(a)
        z = float(terrain(x, y))
        uv(
            "Concrete aggregate contact",
            (x, y, z + 0.022),
            (
                rng.uniform(0.018, 0.09),
                rng.uniform(0.015, 0.07),
                rng.uniform(0.012, 0.035),
            ),
            rockm,
            segments=8,
            rings=4,
        )
    # Aircraft root and continuous loft shell.
    heli = bpy.data.objects.new("RESCUE aircraft animated root", None)
    bpy.context.collection.objects.link(heli)
    coord = bpy.data.objects.new("Aircraft paint metre coordinates", None)
    bpy.context.collection.objects.link(coord)
    coord.parent = heli
    body = material("Continuous red white paint", (0.8, 0.8, 0.8), 0.29, 0.13)
    nt = body.node_tree
    bs = nt.nodes.get("Principled BSDF")
    bs.inputs["Coat Weight"].default_value = 0.35
    bs.inputs["Coat Roughness"].default_value = 0.16
    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.object = coord
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = 0.065
    nt.links.new(sep.outputs["X"], mul.inputs[0])
    add = nt.nodes.new("ShaderNodeMath")
    add.operation = "ADD"
    add.inputs[1].default_value = 1.82
    nt.links.new(mul.outputs[0], add.inputs[0])
    sub = nt.nodes.new("ShaderNodeMath")
    sub.operation = "SUBTRACT"
    nt.links.new(sep.outputs["Z"], sub.inputs[0])
    nt.links.new(add.outputs[0], sub.inputs[1])
    mapn = nt.nodes.new("ShaderNodeMapRange")
    mapn.inputs["From Min"].default_value = -0.008
    mapn.inputs["From Max"].default_value = 0.008
    nt.links.new(sub.outputs[0], mapn.inputs[0])
    mix = nt.nodes.new("ShaderNodeMixRGB")
    mix.inputs[1].default_value = (0.57, 0.013, 0.020, 1)
    mix.inputs[2].default_value = (0.82, 0.86, 0.84, 1)
    nt.links.new(mapn.outputs[0], mix.inputs[0])
    nt.links.new(mix.outputs[0], bs.inputs["Base Color"])
    noise_surface(body, 17, 0.1, 0.0002, (0.27, 0.34))
    rings = [
        (-3.35, 0.10, 0.13, 1.53),
        (-3.19, 0.42, 0.36, 1.62),
        (-2.92, 0.72, 0.64, 1.76),
        (-2.54, 0.96, 0.87, 1.90),
        (-1.92, 1.08, 0.96, 1.96),
        (-1.25, 1.10, 0.98, 1.98),
        (-0.60, 1.10, 0.98, 1.98),
        (0.1, 1.09, 0.96, 1.99),
        (0.8, 1.03, 0.91, 2.0),
        (1.42, 0.91, 0.80, 2.04),
        (1.98, 0.70, 0.60, 2.1),
        (2.4, 0.41, 0.39, 2.2),
        (2.68, 0.26, 0.28, 2.28),
    ]
    nr = 64
    vv = []
    for x, w, h, z in rings:
        for j in range(nr):
            a = j * 2 * math.pi / nr
            vv.append((x, w * math.sin(a), z + h * math.cos(a)))
    fs = []
    gl = []
    for i in range(len(rings) - 1):
        xc = (rings[i][0] + rings[i + 1][0]) / 2
        for j in range(nr):
            angle = (j + 0.5) * 2 * math.pi / nr
            aa = min(angle, 2 * math.pi - angle)
            face = (
                i * nr + j,
                i * nr + (j + 1) % nr,
                (i + 1) * nr + (j + 1) % nr,
                (i + 1) * nr + j,
            )
            windshield = -3.1 < xc < -1.4 and 0.28 < aa < 1.65
            side = -1.4 < xc < 1.5 and 0.57 < aa < 1.48
            (gl if windshield or side else fs).append(face)
    fs.append(tuple(range(nr - 1, -1, -1)))
    fs.append(tuple((len(rings) - 1) * nr + j for j in range(nr)))
    shell = mesh("Coherent cabin shell", vv, fs, body, heli)
    window = mesh("Continuous transparent window surfaces", vv, gl, glass, heli)
    for ob in [shell, window]:
        for p in ob.data.polygons:
            p.use_smooth = True
        so = ob.modifiers.new("Shell thickness", "SOLIDIFY")
        so.thickness = 0.006 if ob == window else 0.025
        su = ob.modifiers.new("Loft surface refinement", "SUBSURF")
        su.levels = 2
        su.render_levels = 2
    # Contour frame pillars follow actual loft sections, without opaque geometry behind panes.
    for idx in [2, 4, 5, 7, 9]:
        x, w, h, z = rings[idx]
        for side in [-1, 1]:
            coords = []
            for a in np.linspace(0.24, 1.68, 25):
                coords.append(
                    (x, side * (w + 0.014) * math.sin(a), z + (h + 0.014) * math.cos(a))
                )
            curve("Window pillar " + str(idx), coords, 0.029, white, heli)
    # Door outlines below each pane, hinges, recessed step and grab handles.
    for side in [-1, 1]:
        y = side * 1.095
        for x in [-0.7, 0.55]:
            curve(
                "Recessed sliding door seal",
                [
                    (x - 0.48, y, 1.18),
                    (x - 0.50, y, 2.08),
                    (x + 0.5, y, 2.08),
                    (x + 0.52, y, 1.2),
                    (x - 0.48, y, 1.18),
                ],
                0.010,
                dark,
                heli,
            )
            rod(
                "Polished door handle",
                (x + 0.28, y + side * 0.025, 1.97),
                (x + 0.43, y + side * 0.025, 1.97),
                0.022,
                metal,
                heli,
            )
            for xx in [x - 0.46, x + 0.46]:
                cube(
                    "Door hinge",
                    (xx, y, 1.38),
                    (0.08, 0.04, 0.15),
                    metal,
                    heli,
                    bev=0.015,
                )
        cube(
            "Crew step",
            (0, side * 1.24, 0.88),
            (1.4, 0.22, 0.09),
            metal,
            heli,
            bev=0.035,
        )
        rod(
            "Cabin roof grab rail",
            (-0.8, side * 0.92, 2.84),
            (0.7, side * 0.92, 2.84),
            0.024,
            metal,
            heli,
        )
    # Visible cabin depth, instruments, cyclic controls, floor and seats.
    cube("Cabin floor", (-0.35, 0, 1.2), (3.9, 1.8, 0.09), black, heli, bev=0.04)
    cube("Rear bulkhead", (1.42, 0, 1.92), (0.10, 1.45, 1.37), seat, heli, bev=0.06)
    for x in [-1.15, 0.38]:
        for y in [-0.52, 0.52]:
            cube(
                "Crashworthy seat cushion",
                (x, y, 1.47),
                (0.62, 0.55, 0.15),
                seat,
                heli,
                bev=0.075,
            )
            o = cube(
                "Seat back",
                (x + 0.20, y, 1.92),
                (0.13, 0.57, 0.76),
                seat,
                heli,
                bev=0.07,
            )
            o.rotation_euler[1] = -0.14
            curve(
                "Four point harness",
                [
                    (x + 0.10, y - 0.15, 2.25),
                    (x - 0.12, y, 1.56),
                    (x + 0.10, y + 0.15, 2.25),
                ],
                0.018,
                dark,
                heli,
            )
            rod("Seat pedestal", (x, y, 1.2), (x, y, 1.43), 0.055, metal, heli)
    cube(
        "Instrument coaming", (-2.12, 0, 1.82), (0.5, 1.48, 0.18), black, heli, bev=0.07
    )
    inst = material("Powered avionics screens", (0.025, 0.12, 0.14), 0.28)
    ip = inst.node_tree.nodes.get("Principled BSDF")
    ip.inputs["Emission Color"].default_value = (0.08, 0.3, 0.35, 1)
    ip.inputs["Emission Strength"].default_value = 0.8
    for y in [-0.43, 0, 0.43]:
        cube(
            "Avionics display",
            (-1.853, y, 1.83),
            (0.015, 0.30, 0.20),
            inst,
            heli,
            bev=0.01,
        )
    for y in [-0.53, 0.53]:
        curve(
            "Pilot cyclic",
            [(-1.35, y, 1.45), (-1.52, y, 1.79), (-1.48, y, 1.9)],
            0.025,
            black,
            heli,
        )
    # Twin engine nacelles, exhaust throat, louvers, separated service panels.
    for y in [-0.43, 0.43]:
        uv(
            "Twin turbine cowling",
            (0.47, y, 2.93),
            (1.37, 0.45, 0.39),
            body,
            heli,
            48,
            24,
        )
        rod(
            "Exhaust outer sleeve",
            (1.1, y, 2.97),
            (1.85, y, 2.92),
            0.19,
            metal,
            heli,
            24,
        )
        rod(
            "Deep black exhaust aperture",
            (1.86, y, 2.92),
            (1.88, y, 2.915),
            0.145,
            dark,
            heli,
            24,
        )
        for j in range(10):
            cube(
                "Engine intake cooling vane",
                (-0.67 + j * 0.075, y - 0.33, 3.0),
                (0.028, 0.16, 0.18),
                dark,
                heli,
                bev=0.008,
            )
        curve(
            "Cowl service seam",
            [(-0.3, y - 0.41, 2.97), (0.9, y - 0.42, 2.99), (1.35, y - 0.32, 2.98)],
            0.009,
            dark,
            heli,
        )
    # Long tapered tail boom, stabilizers and tail rotor gearbox.
    rod(
        "Structural tapered tail boom",
        (2.1, 0, 2.21),
        (6.86, 0, 2.88),
        0.36,
        body,
        heli,
        48,
        r2=0.115,
    )
    finverts = [(5.97, 0, 2.75), (6.58, 0, 4.21), (7.15, 0, 4.35), (6.90, 0, 2.68)]
    fin = mesh("Swept vertical tail", finverts, [(0, 1, 2, 3)], body, heli)
    so = fin.modifiers.new("Airfoil thickness", "SOLIDIFY")
    so.thickness = 0.095
    bevel(fin, 0.035)
    for side in [-1, 1]:
        wing = mesh(
            "Tailplane",
            [
                (4.95, 0, 2.68),
                (5.58, 0, 2.8),
                (5.49, side * 1.35, 2.8),
                (5.1, side * 1.42, 2.68),
            ],
            [(0, 1, 2, 3)],
            white,
            heli,
        )
        so = wing.modifiers.new("Airfoil", "SOLIDIFY")
        so.thickness = 0.07
        bevel(wing, 0.025)
    # Skid rails contact actual pad at frame one.
    for side in [-1, 1]:
        y = side * 1.17
        curve(
            "Continuous landing skid",
            [
                (-2.6, y, 0.27),
                (-2.36, y, 0.16),
                (-1.92, y, 0.145),
                (1.78, y, 0.145),
                (2.03, y, 0.19),
            ],
            0.065,
            metal,
            heli,
        )
        for x in [-1.48, 0.93]:
            curve(
                "Skid cross support",
                [(x, 0, 1.17), (x, side * 0.70, 0.84), (x, y, 0.18)],
                0.064,
                metal,
                heli,
            )
        for x in [-1.8, 0.6]:
            cube(
                "Skid abrasion shoe",
                (x, y, 0.12),
                (0.46, 0.16, 0.06),
                dark,
                heli,
                bev=0.02,
            )
    rod("Main rotor mast", (-0.35, 0, 2.96), (-0.35, 0, 3.84), 0.105, metal, heli, 24)
    uv("Rotor transmission fairing", (-0.35, 0, 3.27), (0.44, 0.39, 0.22), white, heli)
    for z, rr in [(3.48, 0.32), (3.61, 0.21), (3.78, 0.28)]:
        rod(
            "Swashplate",
            (-0.35, 0, z - 0.035),
            (-0.35, 0, z + 0.035),
            rr,
            metal,
            heli,
            32,
        )
    rotor = bpy.data.objects.new("Main rotor 360 RPM continuous", None)
    bpy.context.collection.objects.link(rotor)
    rotor.parent = heli
    rotor.location = (-0.35, 0, 3.88)
    for j in range(4):
        a = j * math.pi / 2
        verts = [
            (0.28, -0.12, 0),
            (0.8, -0.19, 0.015),
            (4.80, -0.18, 0.005),
            (5.2, -0.11, -0.045),
            (5.2, 0.09, -0.02),
            (0.8, 0.18, 0.015),
        ]
        verts = [
            (x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a), z)
            for x, y, z in verts
        ]
        blade = mesh(
            "Composite main blade " + str(j), verts, [tuple(range(6))], dark, rotor
        )
        so = blade.modifiers.new("Blade airfoil", "SOLIDIFY")
        so.thickness = 0.027
        bevel(blade, 0.009)
        rod(
            "Pitch linkage",
            (0.28 * math.cos(a), 0.28 * math.sin(a), -0.15),
            (0.65 * math.cos(a), 0.65 * math.sin(a), 0),
            0.028,
            metal,
            rotor,
        )
    uv("Main rotor hub cap", (0, 0, 0.04), (0.28, 0.28, 0.1), metal, rotor)
    tr = bpy.data.objects.new("Tail rotor 1900 RPM continuous", None)
    bpy.context.collection.objects.link(tr)
    tr.parent = heli
    tr.location = (6.77, -0.23, 2.96)
    tr.rotation_euler = (math.pi / 2, 0, 0)
    rod("Tail rotor shaft", (6.77, -0.1, 2.96), (6.77, -0.33, 2.96), 0.082, metal, heli)
    for j in range(4):
        a = j * math.pi / 2
        verts = [(0.12, -0.055, 0), (0.91, -0.06, 0), (0.98, 0.08, 0), (0.15, 0.075, 0)]
        verts = [
            (x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a), z)
            for x, y, z in verts
        ]
        bl = mesh("Tail rotor airfoil", verts, [(0, 1, 2, 3)], dark, tr)
        so = bl.modifiers.new("Tail airfoil thickness", "SOLIDIFY")
        so.thickness = 0.018
    uv("Tail hub", (0, 0, 0.04), (0.13, 0.13, 0.08), metal, tr)
    # Antennas, cable cutter, nav lighting, rivet rows and rescue identity.
    rod(
        "Wire strike upper cutter",
        (-1.72, 0, 2.82),
        (-1.23, 0, 3.22),
        0.025,
        metal,
        heli,
    )
    rod("Nose aerial", (-3.12, 0, 1.32), (-3.35, 0, 1.01), 0.014, dark, heli)
    rod("Roof whip antenna", (0.9, 0.15, 3.22), (0.7, 0.15, 3.83), 0.014, dark, heli)
    curve("Tail aerial cable", [(2.25, 0.1, 2.51), (6.75, 0.1, 3.8)], 0.008, dark, heli)
    for side in [-1, 1]:
        y = side * 1.112
        # Side typography aligned with x horizontal and z vertical.
        rot = (math.pi / 2, 0, 0) if side == -1 else (math.pi / 2, 0, math.pi)
        text("RESCUE identity", "RESCUE", (0.2, y, 1.56), 0.285, mark, heli, rot)
        text(
            "Medical unit call sign",
            "AIR MEDICAL  /  07",
            (0.1, y, 1.31),
            0.095,
            mark,
            heli,
            rot,
        )
        for j in range(36):
            x = -1.4 + j * 0.085
            uv(
                "Flush panel rivet",
                (x, y, 1.20),
                (0.012, 0.009, 0.012),
                metal,
                heli,
                8,
                4,
            )
        for xx in [-1.5, 0.98]:
            for k in range(12):
                uv(
                    "Door vertical rivet",
                    (xx, y, 1.28 + k * 0.055),
                    (0.011, 0.009, 0.011),
                    metal,
                    heli,
                    8,
                    4,
                )
        cube(
            "Medical cross vertical",
            (0.97, side * 1.025, 2.17),
            (0.08, 0.008, 0.29),
            red,
            heli,
            bev=0.005,
        )
        cube(
            "Medical cross horizontal",
            (0.97, side * 1.025, 2.17),
            (0.28, 0.008, 0.08),
            red,
            heli,
            bev=0.005,
        )
    text("Tail registration", "N407RX", (4.35, -0.205, 2.63), 0.17, mark, heli)
    lamp = material("Navigation beacon lens", (0.7, 0.01, 0.005), 0.2)
    p = lamp.node_tree.nodes.get("Principled BSDF")
    p.inputs["Emission Color"].default_value = (1, 0.02, 0.005, 1)
    p.inputs["Emission Strength"].default_value = 3
    uv("Navigation red beacon", (1.1, 0, 3.33), (0.09, 0.09, 0.06), lamp, heli)
    # Physically integrated foliage. Static grass surrounds spring-driven root patches.
    while not (CACHE / "physics.done").exists():
        if (CACHE / "grass_roots.npy").exists():
            break
        time.sleep(1)
    roots = np.load(CACHE / "grass_roots.npy")
    bendcache = None

    # Blades have a rib and tapered tip. No alpha-card transparency.
    def grass_mesh(name, points, interactive=False):
        vs = []
        fs = []
        spec = []
        for i, (x, y) in enumerate(points):
            z = float(terrain(x, y))
            height = rng.uniform(0.12, 0.48) if y > -9 else rng.uniform(0.35, 0.82)
            angle = rng.uniform(0, 6.28)
            width = rng.uniform(0.011, 0.025)
            w = np.array([math.cos(angle), math.sin(angle)]) * width
            lean = np.array([math.cos(angle + 1), math.sin(angle + 1)]) * height * 0.15
            a = len(vs)
            vs.extend(
                [
                    (x - w[0], y - w[1], z),
                    (x + w[0], y + w[1], z),
                    (
                        x - w[0] * 0.60 + lean[0] * 0.3,
                        y - w[1] * 0.60 + lean[1] * 0.3,
                        z + height * 0.5,
                    ),
                    (
                        x + w[0] * 0.60 + lean[0] * 0.3,
                        y + w[1] * 0.60 + lean[1] * 0.3,
                        z + height * 0.5,
                    ),
                    (x + lean[0], y + lean[1], z + height),
                ]
            )
            fs.extend([(a, a + 1, a + 3, a + 2), (a + 2, a + 3, a + 4)])
            spec.append(height)
        ob = mesh(name, vs, fs)
        for ma in grassm:
            ob.data.materials.append(ma)
        for p in ob.data.polygons:
            p.material_index = rng.choices(range(5), [3, 4, 2, 1, 2])[0]
        return ob, np.array(spec)

    # Cluster-based occupancy, ecological ranges, clear approach corridor.
    points = []
    for i in range(29000):
        x = rng.uniform(-45, 48)
        y = rng.uniform(-30, 70)
        rad = math.hypot(x, y)
        den = 0.55 + 0.35 * math.sin(x * 0.41 + y * 0.13) * math.cos(y * 0.33)
        if rad < 6.25 or rng.random() > den:
            continue
        for k in range(rng.randint(2, 4)):
            xx = x + rng.uniform(-0.15, 0.15)
            yy = y + rng.uniform(-0.15, 0.15)
            if math.hypot(xx, yy) > 6.28:
                points.append((xx, yy))
    static, _ = grass_mesh("Clustered heterogeneous meadow grass", points)
    dyn, heights = grass_mesh("Spring solved downwash grass", roots, True)
    # Await full physics, then embed deformation snapshots so blend is portable for grass.
    while not (CACHE / "physics.done").exists():
        time.sleep(1)
    bcache = np.load(CACHE / "grass_bend.npy")
    base = np.array([v.co[:] for v in dyn.data.vertices])
    dyn.shape_key_add(name="Rest")
    samples = list(range(0, 240, 8))
    samples.append(239)
    for fi in samples:
        key = dyn.shape_key_add(name=f"Physical spring frame {fi+1:04d}")
        arr = base.copy()
        disp = bcache[fi] * heights[:, None]
        for j, factor in [(2, 0.28), (3, 0.28), (4, 1.0)]:
            arr[j::5, :2] += disp * factor
            arr[j::5, 2] -= np.minimum(
                np.linalg.norm(disp, axis=1) * (0.06 if j < 4 else 0.25), heights * 0.42
            )
        key.data.foreach_set("co", arr.ravel())
        key.value = 0
        key.keyframe_insert(data_path="value", frame=max(1, fi - 7))
        key.value = 1
        key.keyframe_insert(data_path="value", frame=fi + 1)
        key.value = 0
        key.keyframe_insert(data_path="value", frame=min(248, fi + 9))
    if dyn.data.shape_keys.animation_data:
        for fc in dyn.data.shape_keys.animation_data.action.fcurves:
            for k in fc.keyframe_points:
                k.interpolation = "LINEAR"
    # Wind-thrown leaves and grass clippings, actual Newton-drag positions baked from shared airflow.
    leaves = np.load(CACHE / "leaves.npy")
    for i in range(260):
        leaf = mesh(
            "Simulated loose grass fragment",
            [(0, 0, 0), (0.095, 0.015, 0.002), (0.18, 0, 0), (0.095, -0.015, -0.002)],
            [(0, 1, 2), (0, 2, 3)],
            grassm[3],
        )
        leaf.scale = (rng.uniform(0.6, 1.7),) * 3
        for f in range(0, 240, 4):
            leaf.location = leaves[f, i]
            leaf.rotation_euler = (f * 0.12 + i, f * 0.08, i * 0.7)
            leaf.keyframe_insert(data_path="location", frame=f + 1)
            leaf.keyframe_insert(data_path="rotation_euler", frame=f + 1)
    # Distant ridges authored as asymmetric overlapping landforms, with irregular woodland.
    hillm = material("Distant cool heath", (0.065, 0.105, 0.085), 0.96)
    for hi, (cx, cy, span, peak) in enumerate(
        [(-44, 100, 100, 16), (42, 142, 130, 25), (-55, 210, 200, 38)]
    ):
        vs = []
        fs = []
        for j in range(30):
            y = cy - 25 + j * 2.3
            for i in range(110):
                x = cx - span / 2 + i * span / 109
                z = (
                    peak
                    * math.exp(-(((x - cx) / (span * 0.39)) ** 2))
                    * math.exp(-(((y - cy) / 30) ** 2))
                )
                z += 1.4 * math.sin(x * 0.16 + hi) * math.sin(
                    y * 0.15
                ) + 0.5 * math.sin(x * 0.43 + y * 0.18)
                vs.append((x, y, z - 0.9))
        for j in range(29):
            for i in range(109):
                a = j * 110 + i
                fs.append((a, a + 1, a + 111, a + 110))
        ob = mesh("Receding authored ridge " + str(hi), vs, fs, hillm)
        for p in ob.data.polygons:
            p.use_smooth = True
    bark = material("Wind worn bark", (0.10, 0.07, 0.035), 0.9)
    leafmat = grassm[4]
    # Shared branch geometry silhouettes, irregular open clusters rather than spherical crowns.
    tv = []
    tf = []

    def tree_branch(a, b, r):
        start = len(tv)
        a = Vector(a)
        b = Vector(b)
        d = (b - a).normalized()
        u = d.cross(Vector((0, 1, 0))).normalized()
        w = d.cross(u)
        for point, rr in [(a, r), (b, r * 0.23)]:
            for j in range(6):
                p = point + rr * (
                    u * math.cos(j * math.pi / 3) + w * math.sin(j * math.pi / 3)
                )
                tv.append(tuple(p))
        for j in range(6):
            tf.append(
                (start + j, start + (j + 1) % 6, start + 6 + (j + 1) % 6, start + 6 + j)
            )

    tree_branch((0, 0, 0), (0, 0, 5.6), 0.16)
    for j in range(25):
        a = j * 2.399
        z = 1.7 + j * 0.14
        b = (
            math.cos(a) * rng.uniform(1.1, 2.3),
            math.sin(a) * rng.uniform(1.1, 2.3),
            z + rng.uniform(0.5, 1.6),
        )
        tree_branch((0, 0, z), b, 0.07)
    proto = mesh("Shared branched tree skeleton", tv, tf, bark)
    proto.hide_render = True
    # Leaflets assembled as many asymmetric triangles with open crown gaps.
    lv = []
    lf = []
    for j in range(1150):
        a = rng.random() * 6.28
        rr = rng.random() ** 0.5 * 2.7
        z = rng.uniform(2.4, 6.4)
        x = rr * math.cos(a) * (1 - 0.08 * max(0, z - 4))
        y = rr * math.sin(a)
        k = len(lv)
        sz = rng.uniform(0.06, 0.18)
        lv.extend(
            [(x - sz, y, z), (x + sz, y, z + 0.02), (x, y + sz * 0.65, z + sz * 0.7)]
        )
        lf.append((k, k + 1, k + 2))
    lp = mesh("Shared open tree leaf assembly", lv, lf, leafmat)
    lp.hide_render = True
    for j in range(55):
        x = rng.uniform(-60, 62)
        y = rng.uniform(43, 90)
        # Clear the main vista corridor.
        if -12 < x < 25 and y < 70:
            continue
        sc = rng.uniform(0.6, 1.35)
        ang = rng.random() * 6.28
        for pro in [proto, lp]:
            o = bpy.data.objects.new("Distant irregular woodland", pro.data)
            bpy.context.collection.objects.link(o)
            o.location = (x, y, float(terrain(x, y)))
            o.scale = (sc, sc, sc)
            o.rotation_euler[2] = ang
    # Sparse tall foreground seedheads on left, providing strong asymmetric parallax.
    for j in range(95):
        x = rng.uniform(-10, -5)
        y = rng.uniform(-14, -9)
        z = float(terrain(x, y))
        h = rng.uniform(0.6, 1.25)
        curve(
            "Foreground seed stalk",
            [(x, y, z), (x + 0.06, y + 0.02, z + h * 0.5), (x + 0.16, y + 0.04, z + h)],
            0.009,
            grassm[2],
        )
        for k in range(6):
            uv(
                "Meadow seed head",
                (x + 0.16 + (0.015 if k % 2 else -0.015), y + 0.04, z + h - k * 0.035),
                (0.019, 0.014, 0.028),
                grassm[3],
                segments=8,
                rings=4,
            )
    # Closed depth-stratified haze bounds. No unbounded world extinction.
    hm = bpy.data.materials.new("Bounded distant atmosphere")
    hm.use_nodes = True
    hn = hm.node_tree
    hn.nodes.clear()
    out = hn.nodes.new("ShaderNodeOutputMaterial")
    sc = hn.nodes.new("ShaderNodeVolumeScatter")
    sc.inputs["Color"].default_value = (0.60, 0.70, 0.82, 1)
    sc.inputs["Density"].default_value = 0.0013
    sc.inputs["Anisotropy"].default_value = 0.32
    hn.links.new(sc.outputs[0], out.inputs["Volume"])
    cube("Distance only aerial haze", (0, 130, 32), (360, 230, 80), hm)
    # Mass-conserving grid sequence, optical conversion is explicitly independent from mass.
    volume = bpy.data.volumes.new("Physical dust mass sequence")
    volume.filepath = str(CACHE / "dust" / "dust_0001.vdb")
    volume.is_sequence = True
    volume.frame_start = 1
    volume.frame_duration = 240
    volume.sequence_mode = "CLIP"
    vo = bpy.data.objects.new("Rotor downwash simulated dust", volume)
    bpy.context.collection.objects.link(vo)
    dm = bpy.data.materials.new("Suspended golden clay dust")
    dm.use_nodes = True
    dn = dm.node_tree
    dn.nodes.clear()
    out = dn.nodes.new("ShaderNodeOutputMaterial")
    vp = dn.nodes.new("ShaderNodeVolumePrincipled")
    vp.inputs["Color"].default_value = (0.56, 0.38, 0.19, 1)
    vp.inputs["Anisotropy"].default_value = 0.4
    att = dn.nodes.new("ShaderNodeAttribute")
    att.attribute_name = "density"
    mult = dn.nodes.new("ShaderNodeMath")
    mult.operation = "MULTIPLY"
    mult.inputs[1].default_value = 6.5
    dn.links.new(att.outputs["Fac"], mult.inputs[0])
    dn.links.new(mult.outputs[0], vp.inputs["Density"])
    dn.links.new(vp.outputs["Volume"], out.inputs["Volume"])
    volume.materials.append(dm)
    # Low dolly, stable world-space look point while aircraft lifts through the top edge.
    bpy.ops.object.camera_add(location=(-11.8, -22.5, 1.15))
    cam = bpy.context.object
    cam.name = "Cinema low 42mm dolly"
    s.camera = cam
    cam.data.lens = 42
    cam.data.sensor_width = 36
    cam.data.clip_end = 600
    cam.data.dof.use_dof = True
    cam.data.dof.focus_distance = 25.2
    cam.data.dof.aperture_fstop = 4.5
    cam.data.dof.aperture_blades = 7
    for frame in range(1, 241):
        t = (frame - 1) / 24
        hx, hy, h = flight(t)
        heli.location = (hx, hy, h)
        heli.rotation_euler = (
            math.radians(-2) * smooth(5, 9, t),
            math.radians(-4) * smooth(5.5, 9, t),
            math.radians(-3) * smooth(5.5, 9, t),
        )
        heli.keyframe_insert(data_path="location", frame=frame)
        heli.keyframe_insert(data_path="rotation_euler", frame=frame)
        # Integrate angular speed for true shutter motion, including spool-up.
        rpm = 90 + 270 * smooth(0, 2.7, t)
        if frame == 1:
            phase = 0
            tp = 0
        else:
            phase += rpm * 2 * math.pi / 60 / 24
            tp += (470 + 1430 * smooth(0, 2.7, t)) * 2 * math.pi / 60 / 24
        rotor.rotation_euler[2] = phase
        rotor.keyframe_insert(data_path="rotation_euler", frame=frame)
        tr.rotation_euler[2] = tp
        tr.keyframe_insert(data_path="rotation_euler", frame=frame)
        q = (frame - 1) / 239
        cam.location = (-11.8 + 2.8 * q, -22.5 + 1.25 * q, 1.15 + 0.18 * q)
        target = Vector((0.1 + 0.45 * q, 0.4, 2.37 + 0.16 * q))
        cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
        cam.keyframe_insert(data_path="location", frame=frame)
        cam.keyframe_insert(data_path="rotation_euler", frame=frame)
    for ob in [heli, rotor, tr, cam]:
        for fc in ob.animation_data.action.fcurves:
            for k in fc.keyframe_points:
                k.interpolation = "LINEAR"
    s.frame_set(1)
    s.render.filepath = str(ROOT / "out" / "frames" / "")
    s["physics_model"] = (
        "Shared reduced-order impinging jet plus advected vortex cores. Newton-drag dust/leaves, finite sediment, damped grass springs. Airflow is a reduced-order approximation."
    )
    s["physics_cache_directory"] = str(CACHE)
    s["dust_optical_multiplier"] = 6.5
    # Real-world object and clearance audit, root dimensions recorded separately from rotors.
    bpy.context.view_layer.update()
    audit = {
        "units": "metres",
        "asset_hdri": {"name": hdri.name, "dimensions": list(hdri.size)},
        "rotor_radius": R,
        "pad_radius": 6.3,
        "fuselage_loft_x_range": [-3.35, 2.68],
        "tail_tip_x": 7.15,
        "main_rotor_z": 3.88,
        "skid_min_z": 0.08,
        "pad_top_z": 0.07,
        "grass_root_count": len(roots),
        "static_blade_count": len(points),
        "objects": len(s.objects),
        "cycles_samples": s.cycles.samples,
        "transparent_bounces": s.cycles.transparent_max_bounces,
        "objects_summary": [
            {
                "name": o.name,
                "type": o.type,
                "dimensions": list(o.dimensions),
                "origin": list(o.location),
            }
            for o in [shell, window, padob, land, static, dyn, vo, cam]
        ],
    }
    (ROOT / "out" / "asset_audit.json").write_text(json.dumps(audit, indent=2))
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / "out" / "scene.blend"))
    print("BUILD COMPLETE", flush=True)


def gpu():
    p = bpy.context.preferences.addons["cycles"].preferences
    p.compute_device_type = "OPTIX"
    p.get_devices()
    for d in p.devices:
        d.use = d.type == "OPTIX"
    bpy.context.scene.cycles.device = "GPU"


def render(a, b, preview=False):
    gpu()
    s = bpy.context.scene
    s.cycles.samples = 64
    s.render.use_persistent_data = True
    s.render.resolution_percentage = 100
    if preview:
        s.cycles.samples = 48
    if "--volume-blur-off" in sys.argv:
        bpy.data.objects["Rotor downwash simulated dust"].data.velocity_scale = 0.0
    for f in range(a, b + 1):
        s.frame_set(f)
        s.render.filepath = str(
            ROOT / "out" / ("preview" if preview else "frames") / f"{f:04d}.png"
        )
        if "--volume-blur-off" in sys.argv:
            s.render.filepath = str(ROOT / "out" / "flow_diagnostics" / f"blur_off_{f:04d}.png")
        bpy.ops.render.render(write_still=True)


def refinement_one():
    s = bpy.context.scene
    r = random.Random(301)
    # Lower background extinction in foreground and stronger aerial separation beyond the field.
    world = s.world
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Strength"].default_value = 0.32
    nt = world.node_tree
    sky = next(n for n in nt.nodes if n.type == "TEX_SKY")
    lp = nt.nodes.new("ShaderNodeLightPath")
    scale = nt.nodes.new("ShaderNodeMath")
    scale.operation = "MULTIPLY_ADD"
    scale.inputs[1].default_value = -0.35
    scale.inputs[2].default_value = 1
    nt.links.new(lp.outputs["Is Glossy Ray"], scale.inputs[0])
    multiply = nt.nodes.new("ShaderNodeMixRGB")
    multiply.blend_type = "MULTIPLY"
    multiply.inputs[0].default_value = 1
    nt.links.new(sky.outputs[0], multiply.inputs[1])
    nt.links.new(scale.outputs[0], multiply.inputs[2])
    nt.links.new(multiply.outputs[0], bg.inputs["Color"])
    bpy.ops.object.light_add(type="AREA", location=(-12, -12, 18))
    o = bpy.context.object
    o.name = "Large cool sky bounce"
    o.data.energy = 1500
    o.data.shape = "DISK"
    o.data.size = 18
    o.data.color = (0.58, 0.72, 1)
    o.rotation_euler = (
        (Vector((0, 0, 1)) - o.location).to_track_quat("-Z", "Y").to_euler()
    )
    sc = bpy.data.materials["Bounded distant atmosphere"].node_tree.nodes
    next(n for n in sc if n.type == "VOLUME_SCATTER").inputs[
        "Density"
    ].default_value = 0.004
    hill = bpy.data.materials["Distant cool heath"]
    noise_surface(hill, 0.6, 0.36, 0.17, (0.85, 0.98))
    nt = hill.node_tree
    p = nt.nodes.get("Principled BSDF")
    no = nt.nodes.new("ShaderNodeTexNoise")
    no.inputs["Scale"].default_value = 0.14
    no.inputs["Detail"].default_value = 5
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["Object"], no.inputs["Vector"])
    ra = nt.nodes.new("ShaderNodeValToRGB")
    ra.color_ramp.elements[0].color = (0.08, 0.13, 0.06, 1)
    ra.color_ramp.elements[1].color = (0.25, 0.30, 0.17, 1)
    nt.links.new(no.outputs["Fac"], ra.inputs[0])
    nt.links.new(ra.outputs[0], p.inputs["Base Color"])
    # Distinct broad slopes with non-periodic multifrequency roughness in silhouette.
    for ob in [o for o in s.objects if o.name.startswith("Receding authored ridge")]:
        for v in ob.data.vertices:
            x, y, z = v.co
            f = max(0, min(1, z / 3))
            v.co.z += f * (
                0.8 * math.sin(x * 0.31 + y * 0.17)
                + 0.36 * math.sin(x * 0.83 + y * 0.24)
                + 0.19 * math.sin(x * 1.46 - y * 0.49)
            )
    # Reduce the upright stalk carpet except in the asymmetric left foreground bank.
    ob = bpy.data.objects["Clustered heterogeneous meadow grass"]
    vs = ob.data.vertices
    for a in range(0, len(vs), 5):
        x, y, z = vs[a].co
        bank = x < -3 and x > -11 and y < -8 and y > -16
        fac = 0.9 if bank else 0.42
        for j in range(2, 5):
            vs[a + j].co.z = z + (vs[a + j].co.z - z) * fac
    # Dense ground turf and fine bent clumps establish organic contact with pad shoulder.
    vv = []
    ff = []
    for i in range(125000):
        x = r.uniform(-26, 30)
        y = r.uniform(-24, 36)
        rad = math.hypot(x, y)
        if rad < 6.32:
            continue
        den = 0.7 + 0.28 * math.sin(x * 0.62 + y * 0.17) * math.cos(y * 0.47)
        if r.random() > den:
            continue
        z = float(terrain(x, y))
        h = r.uniform(0.045, 0.17)
        a = r.random() * 6.28
        w = r.uniform(0.004, 0.009)
        dx = math.cos(a) * w
        dy = math.sin(a) * w
        lx = math.cos(a + 0.8) * h * 0.24
        ly = math.sin(a + 0.8) * h * 0.24
        k = len(vv)
        vv.extend(
            [
                (x - dx, y - dy, z),
                (x + dx, y + dy, z),
                (x + dx * 0.4 + lx * 0.35, y + dy * 0.4 + ly * 0.35, z + h * 0.55),
                (x - dx * 0.4 + lx * 0.35, y - dy * 0.4 + ly * 0.35, z + h * 0.55),
                (x + lx, y + ly, z + h),
            ]
        )
        ff.extend([(k, k + 1, k + 2, k + 3), (k + 3, k + 2, k + 4)])
    ob = mesh("Dense ground turf microclumps", vv, ff)
    for i in range(5):
        ob.data.materials.append(bpy.data.materials["Meadow species " + str(i)])
    for p in ob.data.polygons:
        p.material_index = r.choices(range(5), [3, 4, 2, 0.6, 2])[0]
    # Physical grass deformation rebuilt after the changed flow, roots and rest heights retained.
    while not (CACHE / "physics.done").exists():
        __import__("time").sleep(1)
    bcache = np.load(CACHE / "grass_bend.npy")
    ob = bpy.data.objects["Spring solved downwash grass"]
    base = np.array([v.co[:] for v in ob.data.vertices])
    height = base[4::5, 2] - base[0::5, 2]
    for key in ob.data.shape_keys.key_blocks[1:]:
        fi = int(key.name[-4:]) - 1
        arr = base.copy()
        disp = bcache[fi] * height[:, None]
        for j, fac in [(2, 0.28), (3, 0.28), (4, 1.0)]:
            arr[j::5, :2] += disp * fac
            arr[j::5, 2] -= np.minimum(
                np.linalg.norm(disp, axis=1) * (0.06 if j < 4 else 0.25), height * 0.42
            )
        key.data.foreach_set("co", arr.ravel())
    # Regenerate leaf paths from the current physics, matching original object ordering.
    leaves = np.load(CACHE / "leaves.npy")
    objects = [
        o for o in s.objects if o.name.startswith("Simulated loose grass fragment")
    ]
    objects.sort(key=lambda o: o.name)
    for i, o in enumerate(objects):
        for f in range(0, 240, 4):
            o.location = leaves[f, i]
            o.keyframe_insert(data_path="location", frame=f + 1)
    # Optical cross-section kept separate from the mass transfer.
    nt = bpy.data.materials["Suspended golden clay dust"].node_tree
    next(n for n in nt.nodes if n.type == "MATH").inputs[1].default_value = 15
    s["dust_optical_multiplier"] = 15
    # Pilot helmets and visible suits anchor the real interior behind the front panes.
    heli = bpy.data.objects["RESCUE aircraft animated root"]
    suit = material("Pilot flight suit", (0.09, 0.13, 0.11), 0.75)
    helmet = material("Rescue helmet", (0.7, 0.73, 0.66), 0.43)
    visor = material("Helmet smoked visor", (0.018, 0.032, 0.041), 0.22, 0.2)
    for y in [-0.53, 0.53]:
        uv("Pilot shoulders", (-1.05, y, 1.99), (0.23, 0.22, 0.30), suit, heli)
        uv("Pilot helmet", (-1.15, y, 2.34), (0.17, 0.17, 0.18), helmet, heli)
        uv("Pilot helmet visor", (-1.28, y, 2.34), (0.07, 0.15, 0.09), visor, heli)
        rod(
            "Pilot sleeve",
            (-1.15, y - 0.15, 2.05),
            (-1.45, y - 0.15, 1.86),
            0.055,
            suit,
            heli,
        )
        rod(
            "Pilot forearm", (-1.45, y - 0.15, 1.86), (-1.49, y, 1.9), 0.043, suit, heli
        )
    # Increase motion samples for fast tail blades.
    for o in s.objects:
        if "blade" in o.name.lower() or "airfoil" in o.name.lower():
            if hasattr(o, "cycles"):
                o.cycles.motion_steps = 4
    s.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / "out" / "scene.blend"))
    print("REFINEMENT ONE COMPLETE", flush=True)


def refinement_two():
    s = bpy.context.scene
    r = random.Random(1491)
    # Avoid a second implicit density multiplier inside Principled Volume.
    p = next(
        n
        for n in bpy.data.materials["Suspended golden clay dust"].node_tree.nodes
        if n.type == "PRINCIPLED_VOLUME"
    )
    p.inputs["Density Attribute"].default_value = ""
    # Restore correct local tail-rotor spin axis.
    bpy.data.objects["Tail rotor 1900 RPM continuous"].rotation_mode = "ZYX"
    # Lower non-bank grasses and narrow blades to species-scale leaves.
    ob = bpy.data.objects["Spring solved downwash grass"]
    base = np.array([v.co[:] for v in ob.data.vertices])
    roots = base[0::5, :2].copy()
    heights = base[4::5, 2] - base[0::5, 2]
    bank = (
        (roots[:, 0] > -11)
        & (roots[:, 0] < -3)
        & (roots[:, 1] > -16)
        & (roots[:, 1] < -8)
    )
    fac = np.where(bank, 0.95, 0.52)
    for j in range(1, 5):
        base[j::5, 2] = base[0::5, 2] + (base[j::5, 2] - base[0::5, 2]) * fac
    # Thin lower blade bases and retain physical tip curvature.
    for j in range(4):
        base[j::5, :2] = roots + (base[j::5, :2] - roots) * 0.6
    ob.data.vertices.foreach_set("co", base.ravel())
    ob.data.shape_keys.key_blocks[0].data.foreach_set("co", base.ravel())
    heights *= fac
    # Foreground turf density is concentrated where the low camera sees actual bare ground.
    vv = []
    ff = []
    for i in range(170000):
        x = r.uniform(-19, 24)
        y = r.uniform(-22, 8)
        if math.hypot(x, y) < 6.32:
            continue
        z = float(terrain(x, y))
        h = r.uniform(0.06, 0.22)
        a = r.random() * 6.28
        w = r.uniform(0.006, 0.011)
        dx = math.cos(a) * w
        dy = math.sin(a) * w
        lx = math.cos(a + 0.8) * h * 0.43
        ly = math.sin(a + 0.8) * h * 0.43
        k = len(vv)
        vv.extend(
            [
                (x - dx, y - dy, z),
                (x + dx, y + dy, z),
                (x + dx * 0.4 + lx * 0.4, y + dy * 0.4 + ly * 0.4, z + h * 0.6),
                (x - dx * 0.4 + lx * 0.4, y - dy * 0.4 + ly * 0.4, z + h * 0.6),
                (x + lx, y + ly, z + h),
            ]
        )
        ff.extend([(k, k + 1, k + 2, k + 3), (k + 3, k + 2, k + 4)])
    turf = mesh("Foreground dense fine turf", vv, ff)
    for i in range(5):
        turf.data.materials.append(bpy.data.materials["Meadow species " + str(i)])
    for p in turf.data.polygons:
        p.material_index = r.choices(range(5), [3, 4, 2, 0.5, 2])[0]
    # The last full bake follows the revised nose-leading C2 departure.
    while not (CACHE / "physics.done").exists():
        time.sleep(1)
    bc = np.load(CACHE / "grass_bend.npy")
    for key in ob.data.shape_keys.key_blocks[1:]:
        fi = int(key.name[-4:]) - 1
        arr = base.copy()
        disp = bc[fi] * heights[:, None]
        for j, fac in [(2, 0.28), (3, 0.28), (4, 1.0)]:
            arr[j::5, :2] += disp * fac
            arr[j::5, 2] -= np.minimum(
                np.linalg.norm(disp, axis=1) * (0.06 if j < 4 else 0.25), heights * 0.42
            )
        key.data.foreach_set("co", arr.ravel())
    leaves = np.load(CACHE / "leaves.npy")
    objects = sorted(
        [o for o in s.objects if o.name.startswith("Simulated loose grass fragment")],
        key=lambda o: o.name,
    )
    for i, o in enumerate(objects):
        for f in range(0, 240, 4):
            o.location = leaves[f, i]
            o.keyframe_insert(data_path="location", frame=f + 1)
    h = bpy.data.objects["RESCUE aircraft animated root"]
    for f in range(1, 241):
        h.location = flight((f - 1) / 24)
        h.keyframe_insert(data_path="location", frame=f)
    # Project all aircraft bounds to verify departure timing.
    from bpy_extras.object_utils import world_to_camera_view

    exitrows = []
    children = [
        o
        for o in s.objects
        if o.type == "MESH" and (o.parent == h or (o.parent and o.parent.parent == h))
    ]
    for f in [1, 80, 160, 200, 215, 220, 225, 230, 235, 240]:
        s.frame_set(f)
        bpy.context.view_layer.update()
        points = [
            world_to_camera_view(s, s.camera, o.matrix_world @ Vector(v))
            for o in children
            for v in o.bound_box
        ]
        inside = sum(0 < p.x < 1 and 0 < p.y < 1 for p in points)
        exitrows.append(
            {
                "frame": f,
                "aircraft_bound_corners_inside": inside,
                "min_projected_y": min(p.y for p in points),
                "max_projected_y": max(p.y for p in points),
            }
        )
    (ROOT / "out" / "composition_metrics.json").write_text(
        json.dumps(exitrows, indent=2)
    )
    s.cycles.sample_clamp_indirect = 4
    s.cycles.samples = 64
    s["final_physics_cache_seed"] = 81027
    s["cache_frame_count"] = 240
    s.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / "out" / "scene.blend"))
    print("REFINEMENT TWO COMPLETE", flush=True)


def correct_pad_contacts():
    s = bpy.context.scene
    s.frame_set(1)
    group = bpy.data.node_groups.new("Pad root exclusion", "GeometryNodeTree")
    group.interface.new_socket(
        name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry"
    )
    group.interface.new_socket(
        name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry"
    )
    inp = group.nodes.new("NodeGroupInput")
    out = group.nodes.new("NodeGroupOutput")
    attr = group.nodes.new("GeometryNodeInputNamedAttribute")
    attr.data_type = "BOOLEAN"
    attr.inputs["Name"].default_value = "inside_concrete"
    delete = group.nodes.new("GeometryNodeDeleteGeometry")
    delete.domain = "POINT"
    group.links.new(inp.outputs["Geometry"], delete.inputs["Geometry"])
    group.links.new(attr.outputs["Attribute"], delete.inputs["Selection"])
    group.links.new(delete.outputs["Geometry"], out.inputs["Geometry"])
    counts = {}
    for name in [
        "Clustered heterogeneous meadow grass",
        "Spring solved downwash grass",
        "Dense ground turf microclumps",
        "Foreground dense fine turf",
    ]:
        o = bpy.data.objects[name]
        me = o.data
        co = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        roots = (co[0::5, :2] + co[1::5, :2]) / 2
        bad = np.linalg.norm(roots, axis=1) < 6.32
        counts[name] = int(bad.sum())
        if not bad.any():
            continue
        a = me.attributes.new("inside_concrete", "BOOLEAN", "POINT")
        a.data.foreach_set("value", np.repeat(bad, 5))
        mod = o.modifiers.new("Remove roots inside concrete", "NODES")
        mod.node_group = group
        if not me.shape_keys:
            bpy.context.view_layer.objects.active = o
            bpy.ops.object.modifier_apply(modifier=mod.name)
    print("CONTACT_CORRECTIONS", counts)
    (ROOT / "out" / "contact_checks.json").write_text(json.dumps(counts, indent=2))


def finalize_scene():
    scene = bpy.context.scene
    nodes = bpy.data.materials["Suspended golden clay dust"].node_tree.nodes
    multiplier = next(node for node in nodes if node.type == "MATH")
    multiplier.inputs[1].default_value = 8
    scene["dust_optical_multiplier"] = 8
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1
    correct_pad_contacts()
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / "out" / "scene.blend"))


def repair_scene():
    """Update simulation assemblies while retaining the approved shot and aircraft."""
    scene = bpy.context.scene
    bpy.context.preferences.filepaths.save_version = 0
    scene.frame_set(1)
    blade = bpy.data.objects["Spring solved downwash grass"]
    base = np.array([v.co[:] for v in blade.data.shape_keys.key_blocks[0].data])
    height = base[4::5, 2] - base[0::5, 2]
    bends = np.load(CACHE / "grass_bend.npy")
    blade.shape_key_clear()
    blade.data.vertices.foreach_set("co", base.ravel())
    blade.shape_key_add(name="Rest")
    samples = list(range(0, N, 2)) + [239]
    for index, fi in enumerate(samples):
        key = blade.shape_key_add(name=f"Projected-flow spring frame {fi + 1:04d}")
        vertices = base.copy()
        displacement = bends[fi] * height[:, None]
        for j, factor in [(2, 0.28), (3, 0.28), (4, 1.0)]:
            vertices[j::5, :2] += displacement * factor
            vertices[j::5, 2] -= np.minimum(np.linalg.norm(displacement, axis=1) * (0.06 if j < 4 else 0.25), height * 0.42)
        key.data.foreach_set("co", vertices.ravel())
        previous_frame = samples[index - 1] + 1 if index else 0
        next_frame = samples[index + 1] + 1 if index + 1 < len(samples) else 242
        for frame, value in [(previous_frame, 0.0), (fi + 1, 1.0), (next_frame, 0.0)]:
            key.value = value
            key.keyframe_insert(data_path="value", frame=frame)
    for fcurve in blade.data.shape_keys.animation_data.action.fcurves:
        for key in fcurve.keyframe_points:
            key.interpolation = "LINEAR"
    trajectories = np.load(CACHE / "leaves.npy")
    angles = np.unwrap(np.load(CACHE / "leaf_angles.npy"), axis=0)
    straw = bpy.data.materials.get("Airborne dry grass fiber")
    if straw is None:
        straw = material("Airborne dry grass fiber", (0.57, 0.46, 0.25), 0.72)
        noise_surface(straw, 65, 0.08, 0.0003, (0.65, 0.85))
    fragments = sorted([o for o in scene.objects if o.name.startswith("Simulated loose grass fragment")], key=lambda o: o.name)
    for i, fragment in enumerate(fragments):
        fragment.animation_data_clear()
        if i % 4 == 0:
            fragment.data.materials[0] = straw
        elif i % 4 == 1:
            fragment.data.materials[0] = bpy.data.materials["Meadow species 4"]
        fragment.data.vertices.foreach_set("co", np.array([(0, 0, 0), (0.10, 0.027, 0.006), (0.21, 0, 0), (0.10, -0.027, -0.006)], dtype=np.float32).ravel())
        for fi in list(range(0, N, 2)) + [239]:
            fragment.location = trajectories[fi, i]
            fragment.rotation_euler = angles[fi, i]
            fragment.keyframe_insert(data_path="location", frame=fi + 1)
            fragment.keyframe_insert(data_path="rotation_euler", frame=fi + 1)
        for fcurve in fragment.animation_data.action.fcurves:
            for key in fcurve.keyframe_points:
                key.interpolation = "LINEAR"
        fragment.cycles.motion_steps = 3
    volume = bpy.data.objects["Rotor downwash simulated dust"].data
    volume.filepath = str(CACHE / "dust" / "dust_0001.vdb")
    volume.is_sequence = True
    volume.frame_start = 1
    volume.frame_duration = N
    scene.frame_set(96)
    bpy.context.view_layer.update()
    volume.grids.load()
    volume.velocity_grid = "velocity"
    volume.velocity_unit = "SECOND"
    volume.velocity_scale = 1.0
    scene.frame_set(1)
    nodes = bpy.data.materials["Suspended golden clay dust"].node_tree.nodes
    links = bpy.data.materials["Suspended golden clay dust"].node_tree.links
    principled = next(node for node in nodes if node.type == "PRINCIPLED_VOLUME")
    principled.inputs["Density Attribute"].default_value = ""
    principled.inputs["Anisotropy"].default_value = 0.35
    for node in list(nodes):
        if node.type in ["ATTRIBUTE", "VOLUME_INFO"]:
            nodes.remove(node)
    info = nodes.new("ShaderNodeVolumeInfo")
    multiplier = next(node for node in nodes if node.type == "MATH")
    links.new(info.outputs["Density"], multiplier.inputs[0])
    measured = json.loads((ROOT / "out" / "physics_metrics.json").read_text())
    column = max(measured["frames"][frame - 1]["roll_column_density_p75"] for frame in [96, 144, 192])
    optical = 1.05 / max(column, 0.001)
    multiplier.inputs[1].default_value = optical
    scene["dust_optical_multiplier"] = optical
    scene["dust_calibration_column_kg_m2"] = column
    scene["dust_calibration_tau_target"] = 1.05
    scene["physics_model"] = "Evolved face-sampled MAC airflow. Midpoint self-advection, PCG pressure projection, terrain/pad collision faces, open pressure boundaries, masked vorticity confinement. One projected field drives finite sediment, fragments and damped grass."
    scene["physics_cache_directory"] = str(CACHE)
    scene["final_physics_cache_seed"] = 81027
    scene["cache_frame_count"] = N
    scene.cycles.volume_step_rate = 0.5
    scene.cycles.transparent_max_bounces = 32
    scene.cycles.samples = 64
    scene.cycles.use_denoising = True
    scene["repair_fragment_topology"] = "Four fixed vertices per fragment, LINEAR two-frame transform sampling, subframe motion blur"
    diagnostic = bpy.data.collections.get("FLOW DIAGNOSTICS temporary")
    if diagnostic:
        for object in list(diagnostic.objects):
            bpy.data.objects.remove(object, do_unlink=True)
    else:
        diagnostic = bpy.data.collections.new("FLOW DIAGNOSTICS temporary")
        scene.collection.children.link(diagnostic)
    diagnostic.hide_render = True
    diagnostic.hide_viewport = True
    flow_origin = np.array([-26, -24, -0.8])
    for frame in [48, 96, 144]:
        flow = np.load(CACHE / "flow" / f"velocity_{frame:04d}.npy")
        vertices, edges = [], []
        for ix in range(20, 116, 3):
            for iz in range(3, 19, 2):
                start = flow_origin + np.array([ix, 60, iz]) * 0.4
                vector = flow[ix, 60, iz] * 0.11
                end = start + vector
                k = len(vertices)
                perpendicular = np.array([-vector[2], 0, vector[0]]) * 0.20
                vertices.extend([start, end, end - vector * 0.25 + perpendicular, end - vector * 0.25 - perpendicular])
                edges.extend([(k, k + 1), (k + 1, k + 2), (k + 1, k + 3)])
        data = bpy.data.meshes.new(f"MAC arrows frame {frame}")
        data.from_pydata(vertices, edges, [])
        object = bpy.data.objects.new(data.name, data)
        diagnostic.objects.link(object)
        density = np.load(CACHE / f"density_slice_{frame:04d}.npy")
        vertices, faces, values = [], [], []
        for ix, iz in np.argwhere(density > 0.0001):
            x, z = -25 + ix * 0.26, -0.26 + iz * 0.26
            k = len(vertices)
            vertices.extend([(x, 0, z), (x + 0.26, 0, z), (x + 0.26, 0, z + 0.26), (x, 0, z + 0.26)])
            faces.append((k, k + 1, k + 2, k + 3))
            values.append(float(density[ix, iz]))
        data = bpy.data.meshes.new(f"Center-plane density frame {frame}")
        data.from_pydata(vertices, [], faces)
        attribute = data.attributes.new("density_kg_m3", "FLOAT", "FACE")
        attribute.data.foreach_set("value", values)
        object = bpy.data.objects.new(data.name, data)
        diagnostic.objects.link(object)
    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / "out" / "scene.blend"))
    print("SURGICAL REPAIR COMPLETE", "optical", optical, "column", column, flush=True)

def botanical_repair(stage=2):
    """Replace only the woodland and screen the retained meadow boundary."""
    from bpy_extras.object_utils import world_to_camera_view
    import hashlib

    scene = bpy.context.scene
    scene.frame_set(1)
    bpy.context.preferences.filepaths.save_version = 0
    protected_names = [
        o.name
        for o in scene.objects
        if not any(
            word in o.name for word in ["woodland", "tree", "Botanical", "Edge island"]
        )
    ]

    def geometry_signature():
        signatures = {}
        for name in protected_names:
            ob = bpy.data.objects.get(name)
            if ob is None:
                continue
            record = {"matrix": [list(row) for row in ob.matrix_world]}
            if ob.type == "MESH":
                coordinates = np.empty(len(ob.data.vertices) * 3, dtype=np.float32)
                ob.data.vertices.foreach_get("co", coordinates)
                record["geometry_sha256"] = hashlib.sha256(
                    coordinates.tobytes()
                ).hexdigest()
            signatures[name] = record
        return signatures

    before = geometry_signature()
    old_roots = []
    for ob in list(scene.objects):
        if (
            ob.name.startswith("Distant irregular woodland")
            and ob.data.materials[0].name == "Wind worn bark"
        ):
            old_roots.append(tuple(ob.location[:2]))
        if ob.name.startswith(
            (
                "Distant irregular woodland",
                "Shared branched tree",
                "Shared open tree",
                "Botanical",
                "Edge island",
            )
        ):
            bpy.data.objects.remove(ob, do_unlink=True)
    root_file = ROOT / "out" / "botanical_roots.json"
    if old_roots:
        root_file.write_text(json.dumps(old_roots))
    else:
        old_roots = json.loads(root_file.read_text())
    for collection in list(bpy.data.collections):
        if collection.name.startswith("Botanical"):
            bpy.data.collections.remove(collection)
    for mat in list(bpy.data.materials):
        if mat.name.startswith("Botanical"):
            bpy.data.materials.remove(mat)

    # Blade-local UVs carry one central vein and oblique paired lateral veins.
    leafmat = material("Botanical backlit broadleaf", (0.09, 0.19, 0.025), 0.57)
    nt = leafmat.node_tree
    principled = nt.nodes.get("Principled BSDF")
    output = nt.nodes.get("Material Output")
    uv = nt.nodes.new("ShaderNodeTexCoord")
    separate = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(uv.outputs["UV"], separate.inputs[0])

    def math_node(operation, first=None, second=0):
        node = nt.nodes.new("ShaderNodeMath")
        node.operation = operation
        if first is not None:
            nt.links.new(first, node.inputs[0])
        node.inputs[1].default_value = second
        return node.outputs[0]

    across = math_node("ABSOLUTE", math_node("SUBTRACT", separate.outputs["Y"], 0.5))
    central = math_node("LESS_THAN", across, 0.025)
    length_phase = math_node("MULTIPLY", separate.outputs["X"], 5)
    side_phase = math_node("MULTIPLY", across, 2.7)
    total_phase = nt.nodes.new("ShaderNodeMath")
    total_phase.operation = "ADD"
    nt.links.new(length_phase, total_phase.inputs[0])
    nt.links.new(side_phase, total_phase.inputs[1])
    lateral = math_node(
        "LESS_THAN",
        math_node(
            "ABSOLUTE",
            math_node("SINE", math_node("MULTIPLY", total_phase.outputs[0], math.tau)),
        ),
        0.16,
    )
    vein = nt.nodes.new("ShaderNodeMath")
    vein.operation = "MAXIMUM"
    nt.links.new(central, vein.inputs[0])
    nt.links.new(lateral, vein.inputs[1])
    tint = nt.nodes.new("ShaderNodeAttribute")
    tint.attribute_name = "leaf_tint"
    color = nt.nodes.new("ShaderNodeValToRGB")
    color.color_ramp.elements[0].color = (
        (0.035, 0.085, 0.012, 1) if stage > 1 else (0.028, 0.070, 0.008, 1)
    )
    color.color_ramp.elements[1].color = (
        (0.22, 0.34, 0.065, 1) if stage > 1 else (0.18, 0.29, 0.047, 1)
    )
    nt.links.new(tint.outputs["Fac"], color.inputs[0])
    nt.links.new(color.outputs[0], principled.inputs["Base Color"])
    translucent = nt.nodes.new("ShaderNodeBsdfTranslucent")
    vein_color = nt.nodes.new("ShaderNodeMixRGB")
    vein_color.blend_type = "MULTIPLY"
    vein_color.inputs[2].default_value = (0.42, 0.55, 0.28, 1)
    nt.links.new(vein.outputs[0], vein_color.inputs[0])
    nt.links.new(color.outputs[0], vein_color.inputs[1])
    nt.links.new(vein_color.outputs[0], translucent.inputs["Color"])
    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.inputs[0].default_value = 0.28 if stage < 2 else 0.36
    nt.links.new(principled.outputs[0], mix.inputs[1])
    nt.links.new(translucent.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], output.inputs["Surface"])
    bark = bpy.data.materials["Wind worn bark"]
    variants = bpy.data.collections.new("Botanical crown variants")
    shrub_variants = bpy.data.collections.new("Botanical shrub variants")
    statistics = []
    # Nested collection instances retain branches and blades as separate assemblies.
    for variant in range(8):
        shrub = variant >= 5
        rng = random.Random(19271 + variant * 321)
        height = rng.uniform(5.8, 8.0) if not shrub else rng.uniform(1.25, 2.4)
        diameter = rng.uniform(4.8, 6.6) if not shrub else rng.uniform(2.4, 4.8)
        collection = bpy.data.collections.new(f"Botanical hierarchy {variant}")
        branches = bpy.data.curves.new(
            f"Botanical trunk branches sprays {variant}", "CURVE"
        )
        branches.dimensions = "3D"
        branches.resolution_u = 1
        branches.bevel_depth = 1
        branches.bevel_resolution = 1
        branches.resolution_u = 1
        branches.materials.append(bark)

        def branch(points, radius):
            spline = branches.splines.new("POLY")
            spline.points.add(len(points) - 1)
            for j, (p, v) in enumerate(zip(spline.points, points)):
                p.co = (*v, 1)
                p.radius = radius * (1 - 0.82 * j / (len(points) - 1))

        trunk_top = Vector(
            (rng.uniform(-0.22, 0.22), rng.uniform(-0.2, 0.2), height * 0.88)
        )
        branch(
            [Vector((0, 0, 0)), Vector((0.05, -0.07, height * 0.35)), trunk_top],
            0.13 if not shrub else 0.032,
        )
        verts, faces, uvs, tints = [], [], [], []
        lobes = (
            (11 if stage == 0 else (15 if stage == 1 else 18))
            if not shrub
            else (7 if stage == 0 else 13)
        )
        terminal_count = 8 if stage == 0 else 11
        leaves_per_spray = 13 if not shrub else 16
        for lobe in range(lobes):
            angle = lobe * 2.399 + rng.uniform(-0.4, 0.4)
            spread = diameter * rng.uniform(0.21, 0.36)
            center = Vector(
                (
                    math.cos(angle) * spread,
                    math.sin(angle) * spread,
                    (
                        height * rng.uniform(0.49, 0.82)
                        if not shrub or stage == 0
                        else height * rng.uniform(0.24, 0.75)
                    ),
                )
            )
            if lobe == lobes - 1:
                center = trunk_top + Vector(
                    (0, 0, -height * 0.04 if stage > 1 else height * 0.03)
                )
            attach = Vector((0, 0, center.z * 0.62))
            branch(
                [attach, attach.lerp(center, 0.65) + Vector((0, 0, -0.1)), center],
                0.052 if not shrub else 0.018,
            )
            lobe_radius = diameter * rng.uniform(0.14, 0.21)
            for secondary in range(10 if not shrub or stage > 0 else 7):
                theta = secondary * 2.399 + rng.uniform(-0.35, 0.35)
                terminal = center + Vector(
                    (
                        math.cos(theta) * lobe_radius * rng.uniform(0.45, 0.9),
                        math.sin(theta) * lobe_radius * rng.uniform(0.45, 0.9),
                        rng.uniform(
                            -0.45 if stage < 2 else -0.78, 0.55 if stage < 2 else 0.90
                        )
                        * lobe_radius,
                    )
                )
                branch(
                    [center, center.lerp(terminal, 0.55), terminal],
                    0.012 if not shrub else 0.006,
                )
                for spray in range(terminal_count):
                    extent = diameter * rng.uniform(0.04, 0.075)
                    azimuth = rng.uniform(0, math.tau)
                    tip = terminal + Vector(
                        (
                            math.cos(azimuth) * extent,
                            math.sin(azimuth) * extent,
                            rng.uniform(
                                -0.25 if stage < 2 else -0.6, 0.4 if stage < 2 else 0.7
                            )
                            * extent,
                        )
                    )
                    branch([terminal, tip], 0.0025)
                    for blade in range(leaves_per_spray):
                        center_leaf = terminal.lerp(
                            tip, rng.uniform(0.15, 1.15)
                        ) + Vector(
                            (
                                rng.uniform(-0.12, 0.12),
                                rng.uniform(-0.12, 0.12),
                                rng.uniform(-0.10, 0.10),
                            )
                        )
                        length = rng.uniform(
                            0.13 if stage == 0 else 0.15, 0.24 if stage == 0 else 0.26
                        ) * (0.95 if shrub else 1)
                        width = length * rng.uniform(0.28, 0.44)
                        yaw = rng.uniform(0, math.tau)
                        tilt = rng.uniform(-0.95, 0.8)
                        along = Vector(
                            (
                                math.cos(yaw) * math.cos(tilt),
                                math.sin(yaw) * math.cos(tilt),
                                math.sin(tilt),
                            )
                        )
                        side = Vector(
                            (-math.sin(yaw), math.cos(yaw), rng.uniform(-0.45, 0.45))
                        ).normalized()
                        normal = along.cross(side).normalized()
                        index = len(verts)
                        local = [
                            (0, 0, 0),
                            (0.35, -0.48, 0.025),
                            (0.35, 0, 0.11),
                            (0.35, 0.48, 0.025),
                            (0.72, -0.38, 0.015),
                            (0.72, 0, 0.09),
                            (0.72, 0.38, 0.015),
                            (1, 0, -0.04),
                        ]
                        tint_value = rng.uniform(0.05, 1)
                        for u, v, curve_height in local:
                            verts.append(
                                tuple(
                                    center_leaf
                                    + along * (u * length)
                                    + side * (v * width)
                                    + normal * (curve_height * length)
                                )
                            )
                            uvs.append((u, v + 0.5))
                            tints.append(tint_value)
                        faces.extend(
                            [
                                tuple(index + k for k in f)
                                for f in [
                                    (0, 1, 2),
                                    (0, 2, 3),
                                    (1, 4, 5, 2),
                                    (2, 5, 6, 3),
                                    (4, 7, 5),
                                    (5, 7, 6),
                                ]
                            ]
                        )
        data = bpy.data.meshes.new(f"Botanical curved UV blades {variant}")
        data.from_pydata(verts, [], faces)
        data.materials.append(leafmat)
        data.update()
        uv_layer = data.uv_layers.new(name="Blade UV")
        for poly in data.polygons:
            poly.use_smooth = True
            for loop_index in poly.loop_indices:
                uv_layer.data[loop_index].uv = uvs[data.loops[loop_index].vertex_index]
        attr = data.attributes.new("leaf_tint", "FLOAT", "POINT")
        attr.data.foreach_set("value", tints)
        for name, geometry in [("branches", branches), ("leaves", data)]:
            obj = bpy.data.objects.new(f"Botanical {name} variant {variant}", geometry)
            collection.objects.link(obj)
        proxy = bpy.data.objects.new(f"Botanical crown variant {variant}", None)
        proxy.instance_type = "COLLECTION"
        proxy.instance_collection = collection
        (shrub_variants if shrub else variants).objects.link(proxy)
        statistics.append(
            {
                "variant": variant,
                "height_m": height,
                "design_diameter_m": diameter,
                "leaves": len(verts) // 8,
                "branch_splines": len(branches.splines),
            }
        )

    def population(name, positions, source, seed, scales):
        geometry = bpy.data.meshes.new(name + " roots")
        geometry.from_pydata(
            [(x, y, float(terrain(x, y))) for x, y in positions], [], []
        )
        obj = bpy.data.objects.new(name, geometry)
        scene.collection.objects.link(obj)
        nodes = bpy.data.node_groups.new(name + " instances", "GeometryNodeTree")
        nodes.interface.new_socket(
            name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry"
        )
        nodes.interface.new_socket(
            name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry"
        )
        inp = nodes.nodes.new("NodeGroupInput")
        out = nodes.nodes.new("NodeGroupOutput")
        info = nodes.nodes.new("GeometryNodeCollectionInfo")
        info.inputs["Collection"].default_value = source
        info.inputs["Separate Children"].default_value = True
        info.inputs["Reset Children"].default_value = True
        instance = nodes.nodes.new("GeometryNodeInstanceOnPoints")
        instance.inputs["Pick Instance"].default_value = True
        nodes.links.new(inp.outputs["Geometry"], instance.inputs["Points"])
        nodes.links.new(info.outputs["Instances"], instance.inputs["Instance"])
        nodes.links.new(instance.outputs["Instances"], out.inputs["Geometry"])
        choices = nodes.nodes.new("FunctionNodeRandomValue")
        choices.data_type = "INT"
        choices.inputs["Min"].default_value = 0
        choices.inputs["Max"].default_value = len(source.objects) - 1
        choices.inputs["Seed"].default_value = seed
        nodes.links.new(choices.outputs["Value"], instance.inputs["Instance Index"])
        rotations = nodes.nodes.new("FunctionNodeRandomValue")
        rotations.data_type = "FLOAT_VECTOR"
        rotations.inputs["Min"].default_value = (-0.03, -0.03, 0)
        rotations.inputs["Max"].default_value = (0.03, 0.03, math.tau)
        rotations.inputs["Seed"].default_value = seed + 1
        nodes.links.new(rotations.outputs["Value"], instance.inputs["Rotation"])
        scale = nodes.nodes.new("FunctionNodeRandomValue")
        scale.data_type = "FLOAT_VECTOR"
        scale.inputs["Min"].default_value = (scales[0], scales[0], scales[0])
        scale.inputs["Max"].default_value = (scales[1], scales[1], scales[1])
        scale.inputs["Seed"].default_value = seed + 2
        nodes.links.new(scale.outputs["Value"], instance.inputs["Scale"])
        mod = obj.modifiers.new("Botanical collection variants", "NODES")
        mod.node_group = nodes
        return obj

    population(
        "Botanical retained woodland roots", old_roots, variants, 811, (0.75, 1.20)
    )
    rng = random.Random(45902)
    # Root candidates are projected into both ends of the approved dolly.
    projection = []
    for x in np.arange(-12, 96, 1):
        for y in [42, 48, 57, 66, 77, 88, 96]:
            pixels = []
            for frame in [1, 240]:
                scene.frame_set(frame)
                p = world_to_camera_view(
                    scene, scene.camera, Vector((x, y, float(terrain(x, y))))
                )
                pixels.append((p.x * 1280, (1 - p.y) * 720, p.z))
            projection.append((float(x), float(y), pixels))
    scene.frame_set(1)
    tree_roots = []
    shrub_roots = []
    islands = []
    targets = [45, 205, 440, 670, 940, 1195]
    depths = [42 if stage == 2 else 48, 77, 66, 88, 57, 66]
    for target, depth in zip(targets, depths):
        best = min(
            (p for p in projection if p[1] == depth),
            key=lambda p: abs((p[2][0][0] + p[2][1][0]) * 0.5 - target),
        )
        x, y = best[:2]
        islands.append(
            {"target_px": target, "root_xy": [x, y], "projected_roots": best[2]}
        )
        for j in range(3 if stage == 0 else 4):
            tree_roots.append((x + rng.uniform(-4.8, 4.8), y + rng.uniform(-4.0, 5.5)))
        for j in range(12 if stage == 0 else 19):
            shrub_roots.append((x + rng.uniform(-8, 8), y + rng.uniform(-7, 6)))
    # Smaller, low islands interrupt raw runs while keeping the hill vista open.
    for target in [115, 300, 360, 535, 605, 780, 850, 1065, 1130, 1270]:
        depth = rng.choice([63, 79, 91])
        best = min(
            projection,
            key=lambda p: abs((p[2][0][0] + p[2][1][0]) * 0.5 - target)
            + abs(p[1] - depth) * 2,
        )
        x, y = best[:2]
        for j in range(6 if stage == 0 else 10):
            shrub_roots.append((x + rng.uniform(-3.6, 3.6), y + rng.uniform(-4.3, 4.3)))
    population(
        "Botanical irregular edge crowns", tree_roots, variants, 1318, (0.75, 1.08)
    )
    population(
        "Botanical overlapping understorey islands",
        shrub_roots,
        shrub_variants,
        2116,
        (0.75, 1.35),
    )
    scene.frame_set(1)
    after = geometry_signature()
    changes = [name for name in before if before[name] != after.get(name)]
    if changes:
        raise RuntimeError("Protected scene assemblies changed " + repr(changes))
    report = {
        "stage": stage,
        "variants": statistics,
        "retained_tree_roots": len(old_roots),
        "new_edge_trees": len(tree_roots),
        "new_shrubs": len(shrub_roots),
        "islands": islands,
        "protected_object_count": len(before),
        "protected_changes": changes,
        "leaf_translucent_mix": mix.inputs[0].default_value,
        "cache_directory": str(CACHE),
    }
    (ROOT / "out" / f"botanical_audit_stage{stage}.json").write_text(
        json.dumps(report, indent=2)
    )
    scene["botanical_repair_stage"] = stage
    scene["botanical_leaf_translucent_mix"] = mix.inputs[0].default_value
    scene["botanical_protected_changes"] = len(changes)
    scene["physics_cache_directory"] = str(CACHE)
    bpy.data.objects["Rotor downwash simulated dust"].data.filepath = str(
        CACHE / "dust/dust_0001.vdb"
    )
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / "out" / "scene.blend"))
    print("BOTANICAL REPAIR", json.dumps(report), flush=True)


if "--build" in sys.argv:
    build()
    refinement_one()
    refinement_two()
    finalize_scene()
    repair_scene()
    botanical_repair(int(os.environ.get("ARGUS_BOTANICAL_STAGE", "2")))
elif "--botanical-repair" in sys.argv:
    botanical_repair(int(os.environ.get("ARGUS_BOTANICAL_STAGE", "2")))
elif "--repair" in sys.argv:
    repair_scene()
elif "--render" in sys.argv:
    index = sys.argv.index("--render")
    render(int(sys.argv[index + 1]), int(sys.argv[index + 2]))
elif "--preview" in sys.argv:
    gpu()
    index = sys.argv.index("--preview")
    for frame in map(int, sys.argv[index + 1 :]):
        render(frame, frame, True)

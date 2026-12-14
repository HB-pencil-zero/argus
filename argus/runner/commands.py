"""Build the same student and gate commands for live runs and previews."""

from argus import config


def student_command(backend, name, gpu, minutes):
    if backend["runner"] == "codex":
        return ["bash", str(config.SCRIPTS / backend["student_sh"]), name, str(gpu)]
    return [config.PYTHON, str(config.STUDENTS / backend["student_py"]), name, str(gpu), str(minutes)]


def gate_command(backend, base, card, name, gpu, minutes, feedback=""):
    script = backend["gate_sh"]
    cmd = ["bash", str(config.SCRIPTS / script), base, str(card), name, str(gpu)]
    if backend["runner"] == "codex":
        cmd.append(backend["codex_home"])
    cmd.append(str(minutes))
    if backend["runner"] == "codex" or script == "gate_ds.sh":
        cmd.append(feedback)
    return cmd


def gate_gpu(index, devices, default):
    return devices[index % len(devices)] if devices else default

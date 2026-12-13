"""Running commands and writing files: the only side-effect helpers of this package."""
import os
import subprocess


def output_of(*argv):
    """What the command printed; None if it failed or does not exist."""
    try:
        result = subprocess.run(argv, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout if result.returncode == 0 else None


def succeeds(*argv):
    return output_of(*argv) is not None


def user_service(*args):
    return succeeds("systemctl", "--user", *args)


def service_is_active(name):
    return user_service("is-active", "--quiet", name)


def read_text(path):
    try:
        with open(path) as file:
            return file.read()
    except OSError:
        return ""


def write_text(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as file:
        file.write(content)


def remove_file(path):
    """True if there was one."""
    if not os.path.exists(path):
        return False
    os.remove(path)
    return True

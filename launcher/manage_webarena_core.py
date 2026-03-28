import argparse
import json
import shlex
import subprocess
import sys
import time
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "configs" / "webarena_core.json"

DEFAULT_CONFIG = {
    "host": "localhost",
    "services": {
        "shopping": {
            "container_name": "shopping",
            "image": "shopping_final_0712:latest",
            "port": 7770,
        },
        "shopping_admin": {
            "container_name": "shopping_admin",
            "image": "shopping_admin_final_0719:latest",
            "port": 7780,
        },
        "forum": {
            "container_name": "forum",
            "image": "postmill-populated-exposed-withimg:latest",
            "port": 9999,
        },
        "gitlab": {
            "container_name": "gitlab",
            "image": "gitlab-populated-final-port8023:latest",
            "port": 8023,
            "container_port": 8023,
            "run_args": ["/opt/gitlab/embedded/bin/runsvdir-start"],
        },
    },
}


def run(
    cmd: list[str], check: bool = True, capture: bool = False
) -> subprocess.CompletedProcess:
    print("+", " ".join(shlex.quote(part) for part in cmd))
    return subprocess.run(cmd, check=check, text=True, capture_output=capture)


def docker(
    *args: str, check: bool = True, capture: bool = False
) -> subprocess.CompletedProcess:
    return run(["docker", *args], check=check, capture=capture)


def wait_for_running(name: str, timeout_seconds: int = 300) -> None:
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        if container_running(name):
            return
        time.sleep(2)
    raise RuntimeError(
        f"Container {name} did not reach running state within {timeout_seconds}s"
    )


def wait_for_gitlab_healthy(timeout_seconds: int = 600) -> bool:
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        result = docker(
            "inspect",
            "--format",
            "{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}",
            "gitlab",
            check=False,
            capture=True,
        )
        status = result.stdout.strip()
        print(f"GitLab health status: {status or 'unknown'}")
        if status == "healthy":
            return True
        if status in {"exited", "dead"}:
            return False
        time.sleep(10)
    return False


def recover_gitlab_database() -> None:
    print("Attempting GitLab PostgreSQL recovery...")
    docker(
        "exec",
        "gitlab",
        "rm",
        "-f",
        "/var/opt/gitlab/postgresql/data/postmaster.pid",
        check=False,
    )
    docker(
        "exec",
        "-u",
        "gitlab-psql",
        "gitlab",
        "/opt/gitlab/embedded/bin/pg_resetwal",
        "-f",
        "/var/opt/gitlab/postgresql/data",
        check=False,
    )
    docker("exec", "gitlab", "gitlab-ctl", "restart", check=False)
    time.sleep(30)


def load_config(config_path: Path) -> dict:
    config = json.loads(json.dumps(DEFAULT_CONFIG))
    if config_path.exists():
        user_config = json.loads(config_path.read_text(encoding="utf-8"))
        config["host"] = user_config.get("host", config["host"])
        for service_name, service_defaults in config["services"].items():
            service_defaults.update(
                user_config.get("services", {}).get(service_name, {})
            )
    return config


def write_example_config(target: Path) -> None:
    if target.exists():
        print(f"Config already exists: {target}")
        return
    target.write_text(json.dumps(DEFAULT_CONFIG, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote example config to {target}")


def container_exists(name: str) -> bool:
    result = docker(
        "ps",
        "-a",
        "--filter",
        f"name=^{name}$",
        "--format",
        "{{.Names}}",
        check=False,
        capture=True,
    )
    return name in result.stdout.splitlines()


def container_running(name: str) -> bool:
    result = docker(
        "ps",
        "--filter",
        f"name=^{name}$",
        "--format",
        "{{.Names}}",
        check=False,
        capture=True,
    )
    return name in result.stdout.splitlines()


def ensure_container(service_name: str, service: dict) -> None:
    _ = service_name
    name = service["container_name"]
    if container_exists(name):
        return

    port = service["port"]
    container_port = service.get("container_port", 80)
    cmd = ["run", "--name", name, "-d", "-p", f"{port}:{container_port}"]
    cmd.extend(service.get("extra_run_args", []))
    cmd.append(service["image"])
    cmd.extend(service.get("run_args", []))
    docker(*cmd)


def start_all(config: dict) -> None:
    for service_name, service in config["services"].items():
        ensure_container(service_name, service)
        if not container_running(service["container_name"]):
            docker("start", service["container_name"])
        wait_for_running(service["container_name"])


def stop_all(config: dict) -> None:
    for service in config["services"].values():
        name = service["container_name"]
        if container_exists(name):
            docker("stop", name, check=False)


def remove_all(config: dict) -> None:
    for service in config["services"].values():
        name = service["container_name"]
        if container_exists(name):
            docker("rm", "-f", name, check=False)


def configure_shopping(host: str) -> None:
    docker(
        "exec",
        "shopping",
        "/var/www/magento2/bin/magento",
        "setup:store-config:set",
        f"--base-url=http://{host}:7770",
    )
    docker(
        "exec",
        "shopping",
        "mysql",
        "-u",
        "magentouser",
        "-pMyPassword",
        "magentodb",
        "-e",
        'UPDATE core_config_data SET value="http://%s:7770/" WHERE path = "web/secure/base_url";'
        % host,
    )
    docker("exec", "shopping", "/var/www/magento2/bin/magento", "cache:flush")


def configure_shopping_admin(host: str) -> None:
    docker(
        "exec",
        "shopping_admin",
        "/var/www/magento2/bin/magento",
        "setup:store-config:set",
        f"--base-url=http://{host}:7780",
    )
    docker(
        "exec",
        "shopping_admin",
        "mysql",
        "-u",
        "magentouser",
        "-pMyPassword",
        "magentodb",
        "-e",
        'UPDATE core_config_data SET value="http://%s:7780/" WHERE path = "web/secure/base_url";'
        % host,
    )
    docker(
        "exec",
        "shopping_admin",
        "php",
        "/var/www/magento2/bin/magento",
        "config:set",
        "admin/security/password_is_forced",
        "0",
    )
    docker(
        "exec",
        "shopping_admin",
        "php",
        "/var/www/magento2/bin/magento",
        "config:set",
        "admin/security/password_lifetime",
        "0",
    )
    docker("exec", "shopping_admin", "/var/www/magento2/bin/magento", "cache:flush")


def configure_gitlab(host: str) -> None:
    docker(
        "exec",
        "gitlab",
        "sed",
        "-i",
        f"s|^external_url.*|external_url 'http://{host}:8023'|",
        "/etc/gitlab/gitlab.rb",
    )
    if not wait_for_gitlab_healthy(timeout_seconds=420):
        recover_gitlab_database()
    reconfigure = docker("exec", "gitlab", "gitlab-ctl", "reconfigure", check=False)
    if reconfigure.returncode != 0:
        recover_gitlab_database()
        if not wait_for_gitlab_healthy(timeout_seconds=420):
            raise RuntimeError("GitLab did not become healthy after recovery attempts")
        docker("exec", "gitlab", "gitlab-ctl", "reconfigure")


def configure_all(config: dict, wait_seconds: int) -> None:
    host = config["host"]
    print(f"Waiting {wait_seconds}s for services to warm up...")
    time.sleep(wait_seconds)
    configure_shopping(host)
    configure_shopping_admin(host)
    configure_gitlab(host)


def reset_all(config: dict, wait_seconds: int) -> None:
    stop_all(config)
    remove_all(config)
    start_all(config)
    configure_all(config, wait_seconds)


def status_all(config: dict) -> None:
    for service_name, service in config["services"].items():
        name = service["container_name"]
        result = docker(
            "ps",
            "-a",
            "--filter",
            f"name=^{name}$",
            "--format",
            "{{.Names}} {{.Status}}",
            check=False,
            capture=True,
        )
        status = result.stdout.strip() or "missing"
        print(f"{service_name}: {status}")


def env_all(config: dict) -> None:
    host = config["host"]
    print(f"WA_SHOPPING=http://{host}:7770/")
    print(f"WA_SHOPPING_ADMIN=http://{host}:7780/admin")
    print(f"WA_REDDIT=http://{host}:9999")
    print(f"WA_GITLAB=http://{host}:8023")
    print("WA_WIKIPEDIA=http://placeholder.invalid/wikipedia")
    print("WA_MAP=http://placeholder.invalid")
    print("WA_HOMEPAGE=http://placeholder.invalid")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Manage core WebArena Docker services")
    parser.add_argument(
        "command",
        choices=["init-config", "up", "configure", "reset", "stop", "status", "env"],
    )
    parser.add_argument(
        "--config", default=str(DEFAULT_CONFIG_PATH), help="Path to JSON config file"
    )
    parser.add_argument(
        "--host", default=None, help="Public hostname or IP used by the containers"
    )
    parser.add_argument(
        "--wait-seconds",
        type=int,
        default=90,
        help="Warm-up wait before post-start configuration",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    config_path = Path(args.config)

    if args.command == "init-config":
        write_example_config(config_path)
        return 0

    config = load_config(config_path)
    if args.host:
        config["host"] = args.host

    if args.command == "up":
        start_all(config)
        configure_all(config, args.wait_seconds)
    elif args.command == "configure":
        configure_all(config, args.wait_seconds)
    elif args.command == "reset":
        reset_all(config, args.wait_seconds)
    elif args.command == "stop":
        stop_all(config)
    elif args.command == "status":
        status_all(config)
    elif args.command == "env":
        env_all(config)
    else:
        raise ValueError(f"Unsupported command: {args.command}")

    return 0


if __name__ == "__main__":
    sys.exit(main())

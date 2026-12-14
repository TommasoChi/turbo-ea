"""Development Compose contract. No Docker daemon or live database is used."""

import gzip
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import compose


class DevComposeTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.first = self.checkout("work tree")
        self.second = self.checkout("second")
        env = {
            "COMPOSE_PROJECT_NAME": "unrelated",
            "COMPOSE_FILE": "other.yml",
            "COMPOSE_ENV_FILES": "other.env",
            "COMPOSE_PROFILES": "ai",
            "TURBO_EA_TAG": "latest",
            "POSTGRES_HOST": "external",
            "DOCKER_HOST": "tcp://127.0.0.1:1",
            "DOCKER_CONTEXT": "other",
            "DOCKER_TLS_VERIFY": "1",
            "DOCKER_CERT_PATH": "other",
            "BUILDKIT_HOST": "tcp://127.0.0.1:2",
            "BUILDX_BUILDER": "other",
        }
        clean = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith(("DOCKER_", "TURBO_EA_DEV_"))
        }
        environment = patch.dict(os.environ, clean | env, clear=True)
        environment.start()
        self.addCleanup(environment.stop)

    def checkout(self, name):
        root = self.root / name / "turbo-ea"
        (root / "dev").mkdir(parents=True)
        for file in ("docker-compose.yml", "dev/docker-compose.dev.yml"):
            shutil.copyfile(Path(__file__).resolve().parents[1] / file, root / file)
        (root / ".env").write_text(
            "COMPOSE_PROJECT_NAME=unrelated\nCOMPOSE_PROFILES=ai\nTURBO_EA_TAG=latest\n"
            "POSTGRES_HOST=external\nPOSTGRES_PORT=5555\nPOSTGRES_PASSWORD=fake\n"
            "SECRET_KEY=fake\nHOST_PORT=80\nTLS_HOST_PORT=443\nRESET_DB=true\n"
            "TURBO_EA_URL=http://external\nTURBO_EA_PUBLIC_URL=http://external\n",
            encoding="utf-8",
        )
        return root

    def test_equal_folder_names_have_distinct_stable_ids(self):
        first = compose.project(self.first)
        self.assertRegex(first, r"^turboea-dev-[0-9a-f]{12}$")
        self.assertEqual(first, compose.project(self.first / "dev" / ".."))
        self.assertNotEqual(first, compose.project(self.second))

    def test_remote_context_stops_every_action_before_compose(self):
        for action in ("build", "up", "ps", "down", "backup"):
            with (
                self.subTest(action=action),
                patch.object(
                    subprocess, "check_output", return_value="ssh://other"
                ) as inspect,
                patch.object(subprocess, "run") as run,
                patch.object(subprocess, "Popen") as start,
            ):
                with self.assertRaisesRegex(RuntimeError, "local Docker"):
                    compose.main([action], self.first)
                run.assert_not_called()
                start.assert_not_called()
                self.assertEqual(
                    inspect.call_args.args[0][:3], ["docker", "context", "inspect"]
                )
                env = inspect.call_args.kwargs["env"]
                self.assertFalse(
                    any(k.startswith(("DOCKER_", "BUILDX_", "BUILDKIT_")) for k in env)
                )

    def test_all_actions_target_the_same_checkout(self):
        for action in ("build", "up", "ps", "down"):
            with (
                self.subTest(action=action),
                patch.object(
                    subprocess,
                    "check_output",
                    return_value="unix:///var/run/docker.sock",
                ),
                patch.object(subprocess, "run") as run,
            ):
                compose.main([action], self.first)
                args = run.call_args.args[0]
                self.assertEqual(
                    args[:4], ["docker", "compose", "-p", compose.project(self.first)]
                )
                self.assertIn(action, args)
                self.assertNotIn("-v", args)
                self.assertNotIn("--volumes", args)
                self.assertEqual(run.call_args.kwargs["cwd"], self.first)
                self.assertTrue(run.call_args.kwargs["check"])
                env = run.call_args.kwargs["env"]
                self.assertEqual(env["DOCKER_HOST"], "unix:///var/run/docker.sock")
                self.assertNotIn("DOCKER_CONTEXT", env)
                self.assertNotIn("COMPOSE_FILE", env)
                self.assertNotIn("COMPOSE_ENV_FILES", env)
                self.assertFalse(env.get("COMPOSE_PROFILES"))

    def test_backup_streams_the_same_projects_db_and_publishes_only_on_success(self):
        endpoint = "npipe:////./pipe/dockerDesktopLinuxEngine"
        with (
            patch.object(subprocess, "check_output", return_value=endpoint),
            patch.object(subprocess, "Popen") as start,
        ):
            proc = start.return_value.__enter__.return_value
            proc.stdout = io.BytesIO(b"SELECT 1;\n")
            proc.wait.return_value = 0
            compose.main(["backup"], self.first)
            self.assertEqual(start.call_args.kwargs["env"]["DOCKER_HOST"], endpoint)
            args = start.call_args.args[0]
            self.assertEqual(
                args[:4], ["docker", "compose", "-p", compose.project(self.first)]
            )
            pos = args.index("exec")
            self.assertEqual(args[pos : pos + 3], ["exec", "-T", "db"])
            self.assertIn("pg_dump", args[-1])
            folder = self.first / "backups"
            (archive,) = folder.iterdir()
            self.assertEqual(gzip.decompress(archive.read_bytes()), b"SELECT 1;\n")
            for data, code in ((b"partial", 1), (b"", 0)):
                proc.stdout = io.BytesIO(data)
                proc.wait.return_value = code
                with self.assertRaises((subprocess.CalledProcessError, RuntimeError)):
                    compose.main(["backup"], self.first)
                self.assertEqual(list(folder.iterdir()), [archive])

    def test_backup_runs_a_real_child_and_removes_truncated_output(self):
        folder = self.first / "local backups"
        for code in (0, 3):
            producer = [
                sys.executable,
                "-c",
                f"import sys; sys.stdout.buffer.write(b'fixture sql'); sys.exit({code})",
            ]
            with (
                patch.object(
                    compose, "command", return_value=(producer, os.environ.copy())
                ),
                patch.object(
                    subprocess,
                    "check_output",
                    return_value="unix:///var/run/docker.sock",
                ),
            ):
                if code:
                    with self.assertRaises(subprocess.CalledProcessError):
                        compose.main(["backup", "-o", str(folder)], self.first)
                else:
                    compose.main(["backup", "-o", str(folder)], self.first)
            (archive,) = folder.iterdir()
            self.assertEqual(gzip.decompress(archive.read_bytes()), b"fixture sql")

    def test_opt_in_profiles_and_explicit_ports(self):
        with (
            patch.dict(os.environ, TURBO_EA_DEV_PORT="30200"),
            patch.object(
                subprocess, "check_output", return_value="unix:///var/run/docker.sock"
            ),
            patch.object(subprocess, "run") as run,
        ):
            compose.main(["up", "--profile", "mcp"], self.first)
            args = run.call_args.args[0]
            self.assertEqual(args[-5:], ["--profile", "mcp", "up", "-d", "--build"])
            env = run.call_args.kwargs["env"]
            self.assertEqual(env["HOST_PORT"], "30200")
            self.assertEqual(env["TLS_HOST_PORT"], "30201")
            self.assertEqual(env["TURBO_EA_PUBLIC_URL"], "http://localhost:30200")
            compose.main(["down"], self.first)
            self.assertEqual(run.call_args.args[0][-3:], ["--profile", "*", "down"])

    def test_env_outside_checkout_is_rejected_before_compose(self):
        local = self.first / ".env"
        with patch.object(
            Path,
            "resolve",
            autospec=True,
            side_effect=lambda path: self.second / ".env" if path == local else path,
        ):
            with (
                patch.object(subprocess, "run") as run,
                self.assertRaises(RuntimeError),
            ):
                compose.main(["up"], self.first)
            run.assert_not_called()

    def test_reserved_or_invalid_port_stops_before_docker(self):
        for port in ("80", "65535", "not-a-port"):
            with (
                patch.dict(os.environ, TURBO_EA_DEV_PORT=port),
                patch.object(subprocess, "run") as run,
            ):
                with self.assertRaises(ValueError):
                    compose.main(["up"], self.first)
                run.assert_not_called()

    def test_rendered_projects_isolate_all_images_volumes_ports_and_endpoints(self):
        models = []
        for root in (self.first, self.second):
            command, env = compose.command(root)
            output = subprocess.check_output(
                [*command, "--profile", "mcp", "config", "--format", "json"],
                cwd=root,
                env=env,
            )
            model = json.loads(output)
            models.append(model)
            self.assertEqual(model["name"], compose.project(root))
            services = model["services"]
            self.assertEqual(
                set(services), {"backend", "frontend", "nginx", "db", "mcp-server"}
            )
            for name, service in services.items():
                self.assertEqual(service["build"]["target"], name)
                self.assertTrue(
                    service["image"].endswith(":" + env["TURBO_EA_DEV_TAG"])
                )
                self.assertNotIn("latest", service["image"])
            for volume in model["volumes"].values():
                self.assertTrue(volume["name"].startswith(model["name"] + "_"))
            self.assertEqual(
                model["networks"]["default"]["name"], model["name"] + "_default"
            )
            backend = services["backend"]["environment"]
            self.assertEqual(
                (backend["POSTGRES_HOST"], backend["POSTGRES_PORT"]), ("db", "5432")
            )
            self.assertEqual(backend["RESET_DB"], "false")
            ports = services["nginx"]["ports"]
            self.assertEqual(len(ports), 2)
            self.assertEqual({p["host_ip"] for p in ports}, {"127.0.0.1"})
            self.assertEqual(
                {p["published"] for p in ports},
                {env["HOST_PORT"], env["TLS_HOST_PORT"]},
            )
            mcp = services["mcp-server"]["environment"]
            self.assertEqual(mcp["TURBO_EA_URL"], "http://backend:8000")
            self.assertEqual(
                mcp["MCP_PUBLIC_URL"], "http://localhost:" + env["HOST_PORT"] + "/mcp"
            )
        self.assertNotEqual(models[0]["name"], models[1]["name"])
        for name in models[0]["services"]:
            self.assertNotEqual(
                models[0]["services"][name]["image"],
                models[1]["services"][name]["image"],
            )

    def test_unscoped_overlay_is_rejected(self):
        result = subprocess.run(
            [
                "docker",
                "compose",
                "-p",
                "unrelated",
                "-f",
                "docker-compose.yml",
                "-f",
                "dev/docker-compose.dev.yml",
                "config",
                "--quiet",
            ],
            check=False,
            cwd=self.first,
            capture_output=True,
            text=True,
            env={k: v for k, v in os.environ.items() if not k.startswith("COMPOSE_")},
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("dev/compose.py", result.stderr)


if __name__ == "__main__":
    unittest.main()

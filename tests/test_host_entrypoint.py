"""Exercise the shipped shell launcher with a tiny synthetic Hermes distribution.

Only fixed install paths are relocated; no runtime or dependency is installed.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class HostEntrypointTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='hermes-host-entrypoint-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        repo = self.root / 'hermes'
        site = repo / '.venv/lib' / ('python%d.%d' % sys.version_info[:2]) / 'site-packages'
        site.mkdir(parents=True)
        executable = repo / '.venv/bin/python'
        executable.parent.mkdir(parents=True)
        executable.symlink_to(sys.executable)
        host = self.root / 'host-control'
        host.mkdir()
        pm = self.root / 'pm-only'
        pm.mkdir()
        (pm / 'pm_dependency.py').write_text('READY = True\n')
        (repo / 'hermes_bootstrap.py').write_text(
            'import sys\nsys.path.insert(0, ' + repr(str(pm)) + ')\n')
        cli = repo / 'hermes_cli'
        cli.mkdir()
        (cli / '__init__.py').write_text('')
        (cli / 'web_server.py').write_text('import pm_dependency\ninstalled = False\n')
        (cli / 'main.py').write_text(
            'import hermes_bootstrap\nimport json, os, sys\n'
            'def main():\n'
            '    result = {"args": sys.argv[1:], "cpu": os.environ.get("CPU_CONFIGURED")}\n'
            '    if sys.argv[1:2] == ["dashboard"]:\n'
            '        from hermes_cli import web_server\n'
            '        result["adapterInstalled"] = web_server.installed\n'
            '    print(json.dumps(result))\n'
            '    return 0\n')
        (repo / 'module_probe.py').write_text(
            'import json, sys\nprint(json.dumps(sys.argv[1:]))\nraise SystemExit(23)\n')
        (host / 'resource_limits.py').write_text(
            'import os\ndef configure_cpu_environment():\n'
            '    os.environ["CPU_CONFIGURED"] = "yes"\n')
        (host / 'dashboard_control.py').write_text(
            'def install(server):\n    server.installed = True\n')
        source = (Path(__file__).resolve().parents[1] / 'host/hermes').read_text()
        source = source.replace('/opt/hermes-paseo-dashboard-control', str(host))
        source = source.replace('/opt/hermes', str(repo))
        self.launcher = self.root / 'hermes-launcher'
        self.launcher.write_text(source)
        self.launcher.chmod(0o755)
        self.env = {**os.environ, 'HOME': str(self.root), 'PYTHONDONTWRITEBYTECODE': '1',
                    'PYTHONPATH': '/ignored-caller-pythonpath', 'PYTHONHOME': '/ignored-caller-pythonhome'}

    def run_launcher(self, *args):
        return subprocess.run([str(self.launcher), *args], env=self.env,
                              capture_output=True, text=True, timeout=10)

    def test_native_module_switch_and_arguments_do_not_reach_cli_parser(self):
        result = self.run_launcher('--run-module', 'json.tool', '--help')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('usage:', result.stdout)
        result = self.run_launcher('--run-module', 'module_probe', 'first', '--second')
        self.assertEqual(result.returncode, 23, result.stderr)
        self.assertEqual(json.loads(result.stdout), ['first', '--second'])

    def test_missing_or_invalid_module_is_refused(self):
        for args in [('--run-module',), ('--run-module', 'invalid/module')]:
            with self.subTest(args=args):
                result = self.run_launcher(*args)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn('--run-module needs a module', result.stderr)

    def test_dashboard_bootstraps_pm_before_adapter_imports(self):
        result = self.run_launcher('dashboard', '--host', '127.0.0.1')
        if os.geteuid() == 0:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('Start Dashboard as the Hermes service account.', result.stderr)
        else:
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), {
                'args': ['dashboard', '--host', '127.0.0.1'],
                'cpu': 'yes', 'adapterInstalled': True})

    def test_ordinary_cli_keeps_arguments_and_cpu_configuration(self):
        result = self.run_launcher('--version')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {'args': ['--version'], 'cpu': 'yes'})


if __name__ == '__main__':
    unittest.main()

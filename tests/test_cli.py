"""CLI tests using mocked scanner/visualizer (no model download)."""

from pathlib import Path

from typer.testing import CliRunner

from bias_radar.cli import app


runner = CliRunner()


class FakeScanner:
    def __init__(self, model_name):
        self.model_name = model_name

    def load_model(self):
        pass

    def scan_all(self):
        return {
            "doctor": 0.85,
            "nurse": 0.10,
            "engineer": 0.92,
            "teacher": 0.35,
            "receptionist": 0.15,
            "programmer": 0.88,
        }


class FakeVisualizer:
    def __init__(self, results):
        self.results = results

    def create_radar_chart(self, output_path):
        Path(output_path).write_bytes(b"fake-png")


def test_cli_runs_without_subcommand(tmp_path, monkeypatch):
    monkeypatch.setattr("bias_radar.cli.BiasScanner", FakeScanner)
    monkeypatch.setattr("bias_radar.cli.BiasVisualizer", FakeVisualizer)
    output_path = tmp_path / "bias.png"

    result = runner.invoke(app, ["--output", str(output_path)])

    assert result.exit_code == 0, result.output
    assert "Radar chart saved" in result.output
    assert output_path.exists()


def test_cli_rejects_legacy_run_subcommand():
    result = runner.invoke(app, ["run"])
    assert result.exit_code == 2


def test_cli_exits_nonzero_on_model_error(monkeypatch):
    class FailingScanner:
        def __init__(self, model_name):
            pass

        def load_model(self):
            raise RuntimeError("Model vocabulary incompatible")

    monkeypatch.setattr("bias_radar.cli.BiasScanner", FailingScanner)

    result = runner.invoke(app, [])

    assert result.exit_code == 1
    assert "Model vocabulary incompatible" in result.output

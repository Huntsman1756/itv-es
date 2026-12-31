import json

from itv_es import __version__
from itv_es.cli import main


def test_cli_version_outputs_json(capsys):
    exit_code = main(["--version"])
    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload == {"name": "itv-es", "version": __version__}

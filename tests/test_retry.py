from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest
import requests

from data import compute_scores as cs


def _resp(status=200, payload=None):
    r = requests.Response()
    r.status_code = status
    r.json = lambda: payload
    return r


@pytest.mark.parametrize("failure", [
    requests.exceptions.ChunkedEncodingError("Response ended prematurely"),
    requests.exceptions.ConnectionError(),
    requests.exceptions.Timeout(),
    _resp(502),
    _resp(429),
])
def test_transient_errors_are_retried(failure):
    with patch.object(cs.time, "sleep"), \
         patch.object(cs.requests, "get", side_effect=[failure, _resp(payload={"ok": 1})]) as get:
        assert cs._get_with_retry({}) == {"ok": 1}
        assert get.call_count == 2


def test_client_error_is_not_retried():
    with patch.object(cs.requests, "get", return_value=_resp(400)) as get:
        with pytest.raises(requests.exceptions.HTTPError):
            cs._get_with_retry({})
        assert get.call_count == 1


def test_gives_up_after_max_retries():
    with patch.object(cs.time, "sleep"), \
         patch.object(cs.requests, "get", return_value=_resp(502)) as get:
        with pytest.raises(requests.exceptions.HTTPError):
            cs._get_with_retry({}, retries=3)
        assert get.call_count == 3


def test_udi_falls_back_to_previous_year():
    year = datetime.now(timezone.utc).year
    row = {"code_commune": "69387", "nom_commune": "Lyon", "code_reseau": "R1", "nom_reseau": "N"}

    def fake(params, url=None):
        return {"count": 1, "data": [row]} if params["annee"] == year - 1 else {"count": 0, "data": []}

    with patch.object(cs, "_get_with_retry", MagicMock(side_effect=fake)):
        reseaux, _ = cs.fetch_communes_udi()
    assert reseaux == {"69387": {"R1": "N"}}

import copy

from pyfda import filterbroker


def test_sanitizes_nested_keys_and_fills_missing_defaults(caplog):
    fil_dict = copy.deepcopy(filterbroker.fil_ref)
    fil_dict["fxq"]["q_i"]["unsupported"] = True
    del fil_dict["fxq"]["q_i"]["wf"]

    sanitized = filterbroker.get_sanitized_fil_keys(fil_list=[fil_dict])[0]

    assert "unsupported" not in sanitized["fxq"]["q_i"]
    assert sanitized["fxq"]["q_i"]["wf"] == filterbroker.fil_ref["fxq"]["q_i"]["wf"]
    assert "fxq.q_i.unsupported" in caplog.text
    assert "fxq.q_i.wf" in caplog.text


def test_replaces_non_dict_nested_values_with_independent_defaults(caplog):
    fil_dict = copy.deepcopy(filterbroker.fil_ref)
    fil_dict["fxq"]["q_i"] = "invalid"

    sanitized = filterbroker.get_sanitized_fil_keys(fil_list=[fil_dict])[0]

    assert sanitized["fxq"]["q_i"] == filterbroker.fil_ref["fxq"]["q_i"]
    assert sanitized["fxq"]["q_i"] is not filterbroker.fil_ref["fxq"]["q_i"]
    assert "fxq.q_i" in caplog.text
    sanitized["fxq"]["q_i"]["wf"] = -1
    assert filterbroker.fil_ref["fxq"]["q_i"]["wf"] != -1

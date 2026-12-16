# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Asama Inc.

import logging

from redpool.proxy import RedfishProxy, _apply_select


def test_select_keeps_named_and_odata_properties():
    body = {"@odata.id": "/x", "Name": "n", "Id": "1"}
    assert _apply_select(body, "/redfish/v1/Systems/1?$select=Name") == {
        "@odata.id": "/x",
        "Name": "n",
    }


def test_no_select_is_unchanged():
    body = {"@odata.id": "/x", "Name": "n"}
    assert _apply_select(body, "/redfish/v1/Systems?$top=2") == body


def test_query_string_does_not_affect_normalizer_lookup():
    class Client:
        def get_base_url(self):
            return "https://bmc"

    class DictCache:
        def __init__(self):
            self.d = {}

        def get(self, k):
            return self.d.get(k)

        def set(self, k, v):
            self.d[k] = v

    proxy = RedfishProxy.__new__(RedfishProxy)
    proxy.logger = logging.getLogger("t")
    proxy.objecttype_cache = DictCache()

    plain = proxy.get_normalizer_for_path("/redfish/v1/Systems", Client())
    assert plain is not None
    assert (
        proxy.get_normalizer_for_path("/redfish/v1/Systems?$expand=*", Client())
        is plain
    )
    assert not any("?" in k for k in proxy.objecttype_cache.d)


def test_select_filters_nested_properties_and_preserves_annotations():
    body = {
        "@odata.id": "/redfish/v1/Systems/1",
        "Name": "Server 1",
        "Status": {
            "@odata.type": "#Status.v1_0_0.Status",
            "Health": "OK",
            "State": "Enabled",
        },
        "Model": "Example",
    }

    assert _apply_select(body, "/redfish/v1/Systems/1?$select=Name,Status/Health") == {
        "@odata.id": "/redfish/v1/Systems/1",
        "Name": "Server 1",
        "Status": {
            "@odata.type": "#Status.v1_0_0.Status",
            "Health": "OK",
        },
    }


def test_select_parent_property_keeps_all_nested_properties():
    body = {
        "Status": {"Health": "OK", "State": "Enabled"},
    }

    assert (
        _apply_select(body, "/redfish/v1/Systems/1?$select=Status,Status/Health")
        == body
    )

    assert (
        _apply_select(body, "/redfish/v1/Systems/1?$select=Status/Health,Status")
        == body
    )


def test_select_missing_nested_property_does_not_fabricate_it():
    body = {
        "@odata.id": "/redfish/v1/Systems/1",
        "Status": {
            "@odata.type": "#Status.v1_0_0.Status",
            "State": "Enabled",
        },
    }

    assert _apply_select(body, "/redfish/v1/Systems/1?$select=Status/Health") == {
        "@odata.id": "/redfish/v1/Systems/1",
        "Status": {
            "@odata.type": "#Status.v1_0_0.Status",
        },
    }


def test_select_nested_path_keeps_non_dict_parent_value():
    body = {
        "Members": [{"Name": "One"}, {"Name": "Two"}],
    }

    assert _apply_select(body, "/redfish/v1/Systems/1?$select=Members/Name") == body


def test_select_on_collection_projects_each_member():
    """$select on a collection projects member properties, keeps wrapper."""
    body = {
        "@odata.context": "/redfish/v1/$metadata#ComputerSystemCollection.ComputerSystemCollection",
        "@odata.id": "/redfish/v1/Systems",
        "@odata.type": "#ComputerSystemCollection.ComputerSystemCollection",
        "Name": "Computer System Collection",
        "Members@odata.count": 2,
        "Members": [
            {
                "@odata.id": "/redfish/v1/Systems/1",
                "Id": "1",
                "Name": "System One",
                "Model": "Model A",
            },
            {
                "@odata.id": "/redfish/v1/Systems/2",
                "Id": "2",
                "Name": "System Two",
                "Model": "Model B",
            },
        ],
    }

    result = _apply_select(body, "/redfish/v1/Systems?$select=Id,Name")

    # Collection wrapper preserved
    assert result["@odata.context"] == body["@odata.context"]
    assert result["@odata.id"] == body["@odata.id"]
    assert result["@odata.type"] == body["@odata.type"]
    assert result["Name"] == body["Name"]
    assert result["Members@odata.count"] == body["Members@odata.count"]

    # Members projected
    assert len(result["Members"]) == 2
    assert result["Members"][0] == {
        "@odata.id": "/redfish/v1/Systems/1",
        "Id": "1",
        "Name": "System One",
    }
    assert result["Members"][1] == {
        "@odata.id": "/redfish/v1/Systems/2",
        "Id": "2",
        "Name": "System Two",
    }
    # Model dropped from members
    assert "Model" not in result["Members"][0]
    assert "Model" not in result["Members"][1]


def test_select_on_collection_with_reference_members_unchanged():
    """Reference-only members (only @odata.id) are preserved as-is."""
    body = {
        "@odata.id": "/redfish/v1/Systems",
        "@odata.type": "#ComputerSystemCollection.ComputerSystemCollection",
        "Members@odata.count": 2,
        "Members": [
            {"@odata.id": "/redfish/v1/Systems/1"},
            {"@odata.id": "/redfish/v1/Systems/2"},
        ],
    }

    result = _apply_select(body, "/redfish/v1/Systems?$select=Id")

    # Members unchanged (no Id to project, no other properties)
    assert result["Members"] == body["Members"]
    assert result["Members@odata.count"] == 2


def test_select_members_returns_collection_unchanged():
    """$select=Members returns the collection wrapper as received."""
    body = {
        "@odata.id": "/redfish/v1/Systems",
        "@odata.type": "#ComputerSystemCollection.ComputerSystemCollection",
        "Name": "Computer System Collection",
        "Members@odata.count": 1,
        "Members": [
            {"@odata.id": "/redfish/v1/Systems/1", "Id": "1", "Name": "System One"}
        ],
    }

    result = _apply_select(body, "/redfish/v1/Systems?$select=Members")

    assert result == body


def test_select_nested_member_property():
    """$select=Status/Health on a collection projects nested member properties."""
    body = {
        "@odata.id": "/redfish/v1/Systems",
        "@odata.type": "#ComputerSystemCollection.ComputerSystemCollection",
        "Members": [
            {
                "@odata.id": "/redfish/v1/Systems/1",
                "Id": "1",
                "Status": {"Health": "OK", "State": "Enabled"},
            },
            {
                "@odata.id": "/redfish/v1/Systems/2",
                "Id": "2",
                "Status": {"Health": "Warning", "State": "Enabled"},
            },
        ],
    }

    result = _apply_select(body, "/redfish/v1/Systems?$select=Status/Health")

    assert len(result["Members"]) == 2
    assert result["Members"][0] == {
        "@odata.id": "/redfish/v1/Systems/1",
        "Status": {"Health": "OK"},
    }
    assert result["Members"][1] == {
        "@odata.id": "/redfish/v1/Systems/2",
        "Status": {"Health": "Warning"},
    }


def test_select_on_collection_preserves_non_dict_members():
    """Non-dict member entries (if any) are preserved unchanged."""
    body = {
        "@odata.id": "/redfish/v1/Systems",
        "@odata.type": "#ComputerSystemCollection.ComputerSystemCollection",
        "Members": [
            {"@odata.id": "/redfish/v1/Systems/1", "Id": "1"},
            "not-a-dict",  # malformed but should not crash
        ],
    }

    result = _apply_select(body, "/redfish/v1/Systems?$select=Id")

    assert len(result["Members"]) == 2
    assert result["Members"][0] == {"@odata.id": "/redfish/v1/Systems/1", "Id": "1"}
    assert result["Members"][1] == "not-a-dict"


def test_select_on_collection_does_not_mutate_input():
    """Input body is not mutated by _apply_select."""
    body = {
        "@odata.id": "/redfish/v1/Systems",
        "@odata.type": "#ComputerSystemCollection.ComputerSystemCollection",
        "Members": [
            {"@odata.id": "/redfish/v1/Systems/1", "Id": "1", "Name": "System One"}
        ],
    }
    original_members = [m.copy() for m in body["Members"]]

    _apply_select(body, "/redfish/v1/Systems?$select=Id")

    # Original unchanged
    assert body["Members"][0] == original_members[0]
    assert "Name" in body["Members"][0]

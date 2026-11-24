import pytest

from life_mcp.google_drive_inventory_port import GoogleDriveInventoryPort


def test_scoped_drive_query_and_paginated_metadata():
    requests = []
    def read(query):
        requests.append(query)
        return {"files":[{"id":"1Abcdef__123","name":"Dossiê.md","mimeType":"text/markdown",
                          "version":"7","modifiedTime":"2026-11-24T00:00:00Z","size":"52"}],
                "nextPageToken":"page-two"}
    port=GoogleDriveInventoryPort(read)
    children, token=port.list_children("1nP_wcNgtjLYheJJ_6S63b5r-frwWEW69",None)
    assert len(children)==1 and children[0].size==52
    assert token=="page-two"
    assert "trashed = false" in requests[0]["q"]
    assert "1nP_wcNgtjLYheJJ_6S63b5r-frwWEW69" in requests[0]["q"]
    assert requests[0]["pageSize"]=="1000"
    port.list_children("1nP_wcNgtjLYheJJ_6S63b5r-frwWEW69",token)
    assert requests[1]["pageToken"]=="page-two"


def test_drive_gateway_rejects_injected_folder_id():
    port=GoogleDriveInventoryPort(lambda q:{"files":[]})
    with pytest.raises(ValueError,match="folder ID"):
        port.list_children("abc' or trashed = false",None)


@pytest.mark.parametrize("response", [
    {},
    {"files":None},
    {"files":[{"id":"1Abcdef__123","name":"missing mime"}]},
    {"files":[{"id":"1Abcdef__123","name":"yes","mimeType":"text/plain","size":"abc"}]},
    {"files":[],"nextPageToken":42}
])
def test_bad_provider_response_never_returns_partial_inventory(response):
    port=GoogleDriveInventoryPort(lambda q:response)
    with pytest.raises(ValueError):
        port.list_children("1nP_wcNgtjLYheJJ_6S63b5r-frwWEW69",None)

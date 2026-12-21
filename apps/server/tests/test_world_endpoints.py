def test_world_info(client):
    worlds = client.get("system/worlds")
    assert worlds.status_code == 200
    # Discovery also includes worlds with optional presentation channels.
    world_id = "reference"
    assert world_id in {world["label"] for world in worlds.json()}

    response = client.get(f"world/{world_id}/info")
    assert response.status_code == 200
    discovery = response.json()
    assert [channel["channel_id"] for channel in discovery["channels"]] == [
        "ui-style-hints-html",
        "ui-branding",
    ]

    selected = client.get(
        f"world/{world_id}/info",
        params={"channels": "ui-branding,ui-style-hints-html"},
    )
    assert selected.status_code == 200
    assert [section["section_id"] for section in selected.json()["sections"]] == [
        "ui-branding",
        "ui-style-hints-html",
    ]

    unknown = client.get(f"world/{world_id}/info", params={"channels": "ui-unknown"})
    assert unknown.status_code == 400

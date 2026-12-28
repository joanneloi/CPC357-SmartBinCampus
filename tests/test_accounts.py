"""Who may open and change what."""

from SmartBin_Web import accounts, storage


def test_first_start_creates_the_manager_only_on_this_computer(visitor):
    assert visitor.get("/").headers["Location"] == "/setup"
    far = {"REMOTE_ADDR": "192.168.1.50"}
    form = {"name": "boss", "password": "a-long-password"}
    visitor.post("/setup", data=form, environ_base=far)
    assert storage.users() == []
    assert b"at least 8" in visitor.post("/setup", data={"name": "boss", "password": "short"}).data
    assert visitor.post("/setup", data=form).headers["Location"] == "/"
    assert [u["role"] for u in storage.users()] == ["manager"]
    visitor.post("/setup", data={"name": "second", "password": "a-long-password"})
    assert len(storage.users()) == 1


def test_pages_need_an_account_but_reports_do_not(app, client, visitor):
    for url in ("/", "/live", "/planning", "/records", "/manage", "/stickers"):
        assert visitor.get(url).headers["Location"].startswith("/login"), url
    for url in ("/api/map", "/api/live", "/api/records", "/api/manage", "/api/notices"):
        assert visitor.get(url).status_code == 401, url
    assert visitor.post("/api/collect", json={"bin_id": "BIN020"}).status_code == 401
    assert visitor.get("/report/BIN020").status_code == 200
    assert visitor.post("/api/report", json={"bin_id": "BIN020", "kind": "smell"}).status_code == 201


def test_crew_cannot_use_manager_functions(crew):
    assert crew.get("/").status_code == 200 and b"/manage" not in crew.get("/").data
    for url in ("/planning", "/records", "/manage", "/stickers", "/api/planning", "/api/records", "/api/manage"):
        assert crew.get(url).status_code == 403, url
    for url in ("/api/bins", "/api/bins/remove", "/api/users", "/api/users/remove", "/api/timetable"):
        assert crew.post(url, json={"id": "BIN020"}).status_code == 403, url
    assert crew.post("/api/collect", json={"bin_id": "BIN020"}).status_code == 200


def test_login_hides_which_part_is_wrong_and_slows_guessing(client, visitor):
    wrong = visitor.post("/login", data={"name": "boss", "password": "x"})
    nobody = visitor.post("/login", data={"name": "nobody", "password": "x"})
    assert wrong.status_code == nobody.status_code == 401 and wrong.data == nobody.data
    for _ in range(accounts.TRIES):
        visitor.post("/login", data={"name": "boss", "password": "x"})
    late = visitor.post("/login", data={"name": "boss", "password": "a-long-password"})
    assert late.status_code == 401 and b"Too many" in late.data


def test_login_never_leads_to_another_website(client, app):
    for target, goes in (("/planning", "/planning"), ("//evil.example", "/"), ("https://evil.example", "/"),
                         ("/\\evil.example", "/")):
        c = app.test_client()
        r = c.post("/login", query_string={"next": target}, data={"name": "boss", "password": "a-long-password"})
        assert r.headers["Location"] == goes, target


def test_passwords_are_hashed_and_logout_works(client):
    assert "a-long-password" not in str(storage.user("boss"))
    client.post("/logout")
    assert client.get("/api/map").status_code == 401


def test_manager_accounts(client, app):
    post = lambda url, **d: client.post(url, json=d)            # noqa: E731
    assert post("/api/users", name="siti", password="12345678", role="crew").status_code == 200
    assert post("/api/users", name="a b", password="12345678", role="crew").status_code == 400
    assert post("/api/users", name="x-y", password="12345678", role="king").status_code == 400
    assert post("/api/users", name="BOSS", password="12345678", role="crew").status_code == 400
    assert post("/api/users/remove", name="boss").status_code == 400
    assert post("/api/users/remove", name="siti").status_code == 200
    assert [u["username"] for u in storage.users()] == ["boss"]


def test_a_removed_account_is_out_at_once(client, crew):
    assert crew.get("/api/map").status_code == 200
    client.post("/api/users/remove", json={"name": "ali"})
    assert crew.get("/api/map").status_code == 401

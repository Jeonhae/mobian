from mobian.infra.secret_store import SecretStore


class FakeBackend:
    def __init__(self):
        self.values = {}

    def get_password(self, service, username):
        return self.values.get((service, username))

    def set_password(self, service, username, password):
        self.values[(service, username)] = password

    def delete_password(self, service, username):
        self.values.pop((service, username), None)


def test_set_get_delete():
    store = SecretStore(backend=FakeBackend())
    assert store.get() is None
    store.set("sk-test")
    assert store.get() == "sk-test"
    store.delete()
    assert store.get() is None

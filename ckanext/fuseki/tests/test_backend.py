from unittest import mock

import requests as requests_lib
import rdflib
from ckan.plugins import toolkit

from ckanext.fuseki import backend


def _configure(monkeypatch):
    for key, value in {
        "ckanext.fuseki.url": "http://fuseki:3030/",
        "ckanext.fuseki.username": "admin",
        "ckanext.fuseki.password": "secret",
    }.items():
        monkeypatch.setitem(backend.config, key, value)


def test_graph_delete_sends_delete_to_correct_url(monkeypatch):
    """graph_delete must DELETE $/datasets/<id> with the configured credentials."""
    _configure(monkeypatch)
    response = mock.Mock()
    with mock.patch.object(backend.requests, "delete", return_value=response) as delete_call:
        result = backend.graph_delete("my-dataset")

    args, kwargs = delete_call.call_args
    assert args[0] == "http://fuseki:3030/$/datasets/my-dataset"
    assert kwargs["auth"] == ("admin", "secret")
    response.raise_for_status.assert_called_once()
    assert result == {"resource_id": "my-dataset"}


def test_graph_delete_tolerates_http_error(monkeypatch):
    """If Fuseki returns an error (e.g. 404 on a newer instance), graph_delete
    must not raise — the caller should not care whether the dataset was already
    absent."""
    _configure(monkeypatch)
    response = mock.Mock()
    response.raise_for_status.side_effect = requests_lib.HTTPError("404 Not Found")
    with mock.patch.object(backend.requests, "delete", return_value=response):
        result = backend.graph_delete("missing-dataset")

    assert result == {"resource_id": "missing-dataset"}


def test_graph_create_posts_assembly_as_raw_turtle_body(monkeypatch):
    """Fuseki >= 5.5 rejects the multipart upload; the assembly must be sent as
    the raw request body with Content-Type text/turtle."""
    _configure(monkeypatch)
    graph = rdflib.Graph()
    graph.add(
        (
            rdflib.URIRef("urn:test:s"),
            rdflib.URIRef("urn:test:p"),
            rdflib.Literal("ä"),
        )
    )
    monkeypatch.setattr(backend, "create_assembly", lambda *a, **k: graph)
    response = mock.Mock()
    with mock.patch.object(backend.requests, "post", return_value=response) as post:
        backend.graph_create("http://ckan/dataset/x", "ds-id", False, False, "fullOWL", resources=[])

    args, kwargs = post.call_args
    assert args[0] == "http://fuseki:3030/$/datasets"
    assert "files" not in kwargs
    assert kwargs["headers"] == {"Content-Type": "text/turtle"}
    assert isinstance(kwargs["data"], bytes)
    assert "ä".encode("utf-8") in kwargs["data"]
    assert kwargs["auth"] == ("admin", "secret")
    response.raise_for_status.assert_called_once()

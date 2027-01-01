"""Tests for the per-class settings page."""
import pytest
from django.urls import reverse

from results.constants import SCHOOL_CLASSES
from results.models import ClassProfile


@pytest.mark.django_db
def test_class_settings_renders_all_canonical_classes(client):
    resp = client.get(reverse("results:class_settings"))
    assert resp.status_code == 200
    for c in SCHOOL_CLASSES:
        # Each class appears as a label and as a hidden form name.
        assert c.title().encode() in resp.content
        assert f'name="avg_{c}"'.encode() in resp.content


@pytest.mark.django_db
def test_class_settings_saves_per_class_overrides(client):
    payload = {f"avg_{c}": "10.5" if c == "MIDDLE BASIC FIVE" else ""
               for c in SCHOOL_CLASSES}
    resp = client.post(reverse("results:class_settings"), payload)
    assert resp.status_code == 302

    p = ClassProfile.objects.get(class_name="MIDDLE BASIC FIVE")
    assert float(p.average_age_of_class) == 10.5

    kg = ClassProfile.objects.get(class_name="KINDERGARTEN")
    assert kg.average_age_of_class is None


@pytest.mark.django_db
def test_class_settings_rejects_out_of_range(client):
    payload = {f"avg_{c}": "999" for c in SCHOOL_CLASSES}
    resp = client.post(reverse("results:class_settings"), payload, follow=True)
    # No row should have a value > 40.
    assert not ClassProfile.objects.filter(average_age_of_class__gt=40).exists()
    assert b"between 0 and 40" in resp.content


@pytest.mark.django_db
def test_class_settings_rejects_non_numeric(client):
    payload = {f"avg_MIDDLE BASIC FIVE": "ten"}
    resp = client.post(reverse("results:class_settings"), payload, follow=True)
    assert b"not a number" in resp.content
    p = ClassProfile.objects.get(class_name="MIDDLE BASIC FIVE")
    # Pre-seeded row was untouched.
    assert p.average_age_of_class is None


@pytest.mark.django_db
def test_school_settings_page_links_to_class_settings(client):
    resp = client.get(reverse("results:school_settings"))
    assert resp.status_code == 200
    assert reverse("results:class_settings").encode() in resp.content
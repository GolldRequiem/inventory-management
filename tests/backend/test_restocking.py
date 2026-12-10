"""
Tests for restocking order API endpoints.
"""
from datetime import datetime, timedelta

import pytest

import main


@pytest.fixture(autouse=True)
def clear_restocking_orders():
    """Restocking orders live in module memory; reset so tests stay independent."""
    main.restocking_orders.clear()
    yield
    main.restocking_orders.clear()


class TestRestockingEndpoints:
    """Test suite for restocking-related endpoints."""

    def test_demand_forecasts_include_unit_cost(self, client):
        """Test that every demand forecast has a positive unit cost."""
        response = client.get("/api/demand")
        assert response.status_code == 200

        for forecast in response.json():
            assert isinstance(forecast["unit_cost"], (int, float))
            assert forecast["unit_cost"] > 0

    def test_get_restocking_orders_empty(self, client):
        """Test that no restocking orders exist initially."""
        response = client.get("/api/restocking-orders")
        assert response.status_code == 200
        assert response.json() == []

    def test_create_restocking_order_calculation(self, client):
        """Test total, lead time and delivery date are computed server-side."""
        forecasts = {f["item_sku"]: f for f in client.get("/api/demand").json()}
        # WDG-001 is increasing (7 days), BRG-102 is stable (14 days)
        payload = {"items": [{"sku": "WDG-001", "quantity": 10}, {"sku": "BRG-102", "quantity": 2}]}

        response = client.post("/api/restocking-orders", json=payload)
        assert response.status_code == 200

        order = response.json()
        expected_total = 10 * forecasts["WDG-001"]["unit_cost"] + 2 * forecasts["BRG-102"]["unit_cost"]
        assert abs(order["total_cost"] - expected_total) < 0.01
        assert order["lead_time_days"] == 14
        assert order["status"] == "Submitted"
        assert order["order_number"] == "RST-0001"
        assert len(order["items"]) == 2

        submitted = datetime.fromisoformat(order["submitted_date"])
        expected_delivery = datetime.fromisoformat(order["expected_delivery"])
        assert expected_delivery - submitted == timedelta(days=14)

    def test_created_order_appears_newest_first(self, client):
        """Test that submitted orders are listed newest first."""
        client.post("/api/restocking-orders", json={"items": [{"sku": "WDG-001", "quantity": 1}]})
        client.post("/api/restocking-orders", json={"items": [{"sku": "GSK-203", "quantity": 1}]})

        data = client.get("/api/restocking-orders").json()
        assert [o["order_number"] for o in data] == ["RST-0002", "RST-0001"]

    def test_create_restocking_order_empty_items(self, client):
        """Test that an order with no items is rejected."""
        response = client.post("/api/restocking-orders", json={"items": []})
        assert response.status_code == 400
        assert "detail" in response.json()

    def test_create_restocking_order_unknown_sku(self, client):
        """Test that an unknown SKU is rejected and nothing is stored."""
        response = client.post("/api/restocking-orders", json={"items": [{"sku": "NOPE-999", "quantity": 5}]})
        assert response.status_code == 400
        assert "unknown sku" in response.json()["detail"].lower()
        assert client.get("/api/restocking-orders").json() == []

    @pytest.mark.parametrize("quantity", [0, -3])
    def test_create_restocking_order_non_positive_quantity(self, client, quantity):
        """Test that zero or negative quantities are rejected."""
        response = client.post("/api/restocking-orders", json={"items": [{"sku": "WDG-001", "quantity": quantity}]})
        assert response.status_code == 400

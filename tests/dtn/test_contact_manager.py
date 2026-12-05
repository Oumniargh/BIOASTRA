
from app.services.dtn.contact_manager import ContactManager


def test_contact_manager():

    contact_windows = [
        (0, 100),
        (200, 300),
        (400, 500)
    ]

    manager = ContactManager(contact_windows)

    test_cases = [
        (50, "NORMAL", True),
        (150, "NORMAL", False),
        (250, "NORMAL", True),
        (250, "ANOMALOUS", False),
        (350, "NORMAL", False),
        (450, "NORMAL", True)
    ]

    print("BIOASTRA - Contact Manager Test")
    print("--------------------------------")

    for current_time, weather, expected in test_cases:

        result = manager.can_communicate(
            current_time,
            weather
        )

        print(
            f"Time={current_time}s | "
            f"Weather={weather} | "
            f"Communication={result}"
        )

        assert result == expected

    print("\nAll contact tests passed!")


if __name__ == "__main__":
    test_contact_manager()

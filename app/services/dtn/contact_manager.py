
class ContactManager:
    """
    Manages communication availability between the spacecraft
    and the ground station.
    """

    def __init__(self, contact_windows):
        self.contact_windows = contact_windows

    def is_contact_available(self, current_time):
        """
        Check whether a communication window is active.
        """

        for start, end in self.contact_windows:

            if start <= current_time < end:
                return True

        return False

    def is_weather_acceptable(self, weather_status):
        """
        Check whether weather conditions allow communication.
        """

        return weather_status == "NORMAL"

    def can_communicate(self, current_time, weather_status):
        """
        Communication is possible only when both
        contact and weather conditions are acceptable.
        """

        contact_available = self.is_contact_available(current_time)

        weather_acceptable = self.is_weather_acceptable(
            weather_status
        )

        return contact_available and weather_acceptable

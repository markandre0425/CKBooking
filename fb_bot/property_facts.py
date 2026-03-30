PROPERTY_ADDRESS = "The Courtyards Goshen Condominium, Unit 4-224, Leonilla Hill, Baguio City"
WAZE_URL = "https://waze.com/ul/hwdvv2quzm"
GOOGLE_MAPS_URL = "https://maps.app.goo.gl/DdJM3dLjjTWmWAnb9?g_st=ic"


def get_location_response():
    """Returns the official guest-facing location response."""
    return (
        f"We’re located at {PROPERTY_ADDRESS}.\n\n"
        f"Exact Waze: {WAZE_URL}\n"
        f"Google Maps: {GOOGLE_MAPS_URL}\n"
        
    )

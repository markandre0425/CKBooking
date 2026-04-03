import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from property_facts import get_location_response


class PropertyFactsTest(unittest.TestCase):
    def test_location_response_uses_official_links(self):
        response = get_location_response()

        self.assertIn("The Courtyards Goshen Condominium, Unit 4-224, Leonilla Hill, Baguio City", response)
        self.assertIn("https://waze.com/ul/hwdvv2quzm", response)
        self.assertIn("https://maps.app.goo.gl/DdJM3dLjjTWmWAnb9?g_st=ic", response)
        self.assertNotIn("https://maps.app.goo.gl/cktransientinn", response)


if __name__ == "__main__":
    unittest.main()

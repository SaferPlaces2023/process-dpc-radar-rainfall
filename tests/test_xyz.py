import unittest

from process_dpc_radar_retriever import run_dpc_radar_retriever as main_function


class Test(unittest.TestCase):
    """
    Test class for the DPC radar retriever module.
    """

    def test_xyz(self):
        """
        test_xyz checks that the main function runs and returns a dict with a status.
        """
        res = main_function(
            lat_range=[43.8, 44.2],
            long_range=[12.4, 12.9],
            time_range=["2025-03-18T10:00:00", "2025-03-18T11:00:00"],
            out_format="json",
            debug=False,
            verbose=False
        )
        self.assertIsInstance(res, dict, "The main function should return a dictionary.")
        self.assertIn('status', res, "The result should contain a 'status' key.")


if __name__ == '__main__':
    unittest.main()

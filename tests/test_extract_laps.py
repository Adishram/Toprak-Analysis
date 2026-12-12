import unittest
from extract_laps import parse_lap, seconds


class ExtractionTests(unittest.TestCase):
    def test_time_conversion(self):
        self.assertEqual(seconds("1'39.459"),99.459)
        self.assertEqual(seconds('29.792'),29.792)

    def test_wsbk_verified_balaton_toprak_lap3(self):
        row = parse_lap("3 29.792 23.089 27.483 19.095 1'39.459 273,4 14:05'29.995",'worldsbk')
        self.assertEqual([row[f'sector{i}_s'] for i in range(1,5)],[29.792,23.089,27.483,19.095])
        self.assertEqual(row['lap_time_s'],99.459)
        self.assertEqual(row['speed_kmh'],273.4)
        self.assertEqual(row['sector_sum_error_s'],0)

    def test_missing_first_sector_not_shifted(self):
        row = parse_lap("1 23.646 27.835 19.323 1'43.191 115,3 14:02'10.479",'worldsbk')
        self.assertEqual(row['sector1_s'],'')
        self.assertEqual(row['sector2_s'],23.646)
        self.assertEqual(row['lap_time_s'],103.191)

    def test_lap_time_retained_when_all_sectors_missing(self):
        row = parse_lap("7 1'37.401 14:29'04.051",'worldsbk')
        self.assertEqual(row['lap_time_s'],97.401)
        self.assertEqual(row['timing_completeness'],'missing_sectors')
        self.assertEqual(row['sector1_s'],'')

    def test_cancelled_sector_and_lap_flag_retained(self):
        row = parse_lap("12 1'38.362 * 29.341 22.972 27.751 18.298 * 295.8",'motogp')
        self.assertTrue(row['cancellation_flag'])
        self.assertEqual(row['sector4_s'],18.298)

    def test_partial_pit_lap_retained_without_inventing_sectors(self):
        row = parse_lap("1 5'02.757 P 31.973 3'09.744 223.1",'motogp')
        self.assertTrue(row['pit_flag'])
        self.assertEqual(row['lap_time_s'],302.757)
        self.assertEqual(row['sector2_s'],'')

    def test_incomplete_lap_with_no_lap_time_is_rejected(self):
        with self.assertRaises(ValueError):
            parse_lap("10 31.539 29.995 21.092 315,0 14:16'59.265",'worldsbk')

    def test_unexpected_format_rejected(self):
        with self.assertRaises(ValueError):
            parse_lap("3 1'39.459 UNKNOWN 29.792 23.089 27.483 19.095 273.4",'motogp')

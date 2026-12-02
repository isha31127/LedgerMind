import unittest
from app.db.connection import (
    open_pool,
    close_pool,
    check_database_connection,
    connection_pool,
)

class TestDatabaseConnection(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        open_pool()

    @classmethod
    def tearDownClass(cls):
        close_pool()

    def test_database_connection(self):
        check_database_connection()

    def test_connection_acquisition(self):
        with connection_pool.connection() as conn:
            cursor = conn.execute("SELECT 1")
            result = cursor.fetchone()

        self.assertEqual(result, (1,))

if __name__ == "__main__":
    unittest.main()
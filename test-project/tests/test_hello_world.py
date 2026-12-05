import unittest

from hello_world import greeting


class GreetingTests(unittest.TestCase):
    def test_default_greeting(self):
        self.assertEqual(greeting(), "Hello, world!")

    def test_named_greeting(self):
        self.assertEqual(greeting("PI²: X"), "Hello, PI²: X!")


if __name__ == "__main__":
    unittest.main()

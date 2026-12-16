"""Tests for the Markov chain generator (experiment 015)."""

import random
import unittest

from markov import Chain, ChainError

CORPUS = "the cat sat on the mat the cat ate the rat"


class TrainingTests(unittest.TestCase):
    def test_transitions_for_a_tiny_corpus(self):
        chain = Chain(order=2)
        chain.train("a b c a b d")
        self.assertEqual(chain.transitions[("a", "b")], ["c", "d"])
        self.assertEqual(chain.transitions[("b", "c")], ["a"])
        # The final state has no successor, so it is deliberately not a key.
        self.assertNotIn(("b", "d"), chain.transitions)

    def test_order_one(self):
        chain = Chain(order=1)
        chain.train("x y x z")
        self.assertEqual(chain.transitions[("x",)], ["y", "z"])

    def test_bad_order(self):
        with self.assertRaises(ValueError):
            Chain(order=0)


class GenerationTests(unittest.TestCase):
    def setUp(self):
        self.chain = Chain(order=2)
        self.chain.train(CORPUS)

    def test_deterministic_with_a_seed(self):
        a = self.chain.generate(random.Random(7), length=20)
        b = self.chain.generate(random.Random(7), length=20)
        self.assertEqual(a, b)

    def test_every_trigram_exists_in_the_corpus(self):
        words = CORPUS.split()
        trigrams = {tuple(words[i:i + 3]) for i in range(len(words) - 2)}
        for seed in range(30):
            text = self.chain.generate(random.Random(seed), length=25).split()
            for i in range(len(text) - 2):
                self.assertIn(tuple(text[i:i + 3]), trigrams)

    def test_respects_length(self):
        text = self.chain.generate(random.Random(1), length=10).split()
        self.assertLessEqual(len(text), 10 + self.chain.order)

    def test_explicit_start(self):
        text = self.chain.generate(random.Random(0), length=5, start=("the", "cat"))
        self.assertTrue(text.startswith("the cat"))

    def test_unknown_start(self):
        with self.assertRaises(ChainError):
            self.chain.generate(random.Random(0), start=("never", "seen"))

    def test_dead_end_stops_gracefully(self):
        chain = Chain(order=2)
        chain.train("a b c")  # one state with a successor, then a dead end
        self.assertEqual(chain.generate(random.Random(0), length=10, start=("a", "b")), "a b c")

    def test_empty_chain(self):
        with self.assertRaises(ChainError):
            Chain(order=2).generate(random.Random(0))


if __name__ == "__main__":
    unittest.main()

import unittest

from astra2.science import discriminate


class DiscriminateInputShape(unittest.TestCase):
    def setUp(self):
        self.model = {"A": ((), (False,)), "B": (("A",), (False, True))}
        self.observed = {"B": False}
        self.experiments = {"probe": ({"A": True}, "B", 1)}

    def test_none_as_first_model_is_controlled_rejection(self):
        with self.assertRaises(ValueError):
            discriminate({"M1": None}, self.observed, self.experiments, 1)

    def test_none_after_valid_model_is_controlled_rejection(self):
        with self.assertRaises(ValueError):
            discriminate({"M1": self.model, "M2": None}, self.observed, self.experiments, 1)

    def test_list_model_is_controlled_rejection(self):
        with self.assertRaises(ValueError):
            discriminate({"M1": []}, self.observed, self.experiments, 1)

    def test_dict_subclass_is_rejected_consistently(self):
        class ModelDict(dict):
            pass
        with self.assertRaises(ValueError):
            discriminate({"M1": ModelDict(self.model)}, self.observed, self.experiments, 1)

    def test_valid_models_still_work_and_never_authorize_execution(self):
        m1 = {"A": ((), (False,)), "B": (("A",), (False, True))}
        m2 = {"A": ((), (False,)), "B": (("A",), (False, False))}
        result = discriminate({"M1": m1, "M2": m2}, self.observed, self.experiments, 1)
        self.assertEqual(result["compatible"], ["M1", "M2"])
        self.assertEqual(result["designs"], ["probe"])
        self.assertIs(result["execution_authorized"], False)

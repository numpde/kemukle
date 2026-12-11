"""Reject changed chemistry and source metadata at the serialized worker boundary."""
import unittest

from rdkit import Chem

from check_chemistry import verify


def worker_output(smiles):
    parser = Chem.SmilesParserParams()
    parser.removeHs = False
    molecule = Chem.MolFromSmiles(smiles, parser)
    for index, atom in enumerate(molecule.GetAtoms()):
        atom.SetAtomMapNum(index + 1)
    molecule = Chem.AddHs(molecule)
    sources = [
        {"token": atom.GetAtomMapNum() - 1, "hydrogen": False}
        if atom.GetAtomMapNum() else
        {"token": atom.GetNeighbors()[0].GetAtomMapNum() - 1, "hydrogen": True}
        for atom in molecule.GetAtoms()
    ]
    return {"smiles": smiles, "molfile": Chem.MolToMolBlock(molecule), "atomSources": sources}


class ChemistryOracle(unittest.TestCase):
    def test_explicit_hydrogen_source_cannot_move_to_another_parent(self):
        output = worker_output("[H]OCC[H]")
        verify(output)
        sources = output["atomSources"]
        first = next(source for source in sources if not source["hydrogen"] and source["token"] == 0)
        last = next(source for source in sources if not source["hydrogen"] and source["token"] == 4)
        first["token"], last["token"] = last["token"], first["token"]
        with self.assertRaises(AssertionError):
            verify(output)

    def test_generated_hydrogen_metadata_must_name_its_actual_parent(self):
        output = worker_output("CCO")
        verify(output)
        hydrogen = next(source for source in output["atomSources"] if source["hydrogen"] and source["token"] == 0)
        hydrogen["token"] = 1
        with self.assertRaises(AssertionError):
            verify(output)

    def test_a_literal_source_token_cannot_be_claimed_twice(self):
        output = worker_output("[H]OC")
        verify(output)
        hydrogen = next(source for source in output["atomSources"] if source["hydrogen"])
        hydrogen["hydrogen"] = False
        hydrogen["token"] = 0
        with self.assertRaises(AssertionError):
            verify(output)

    def test_atom_identity_changes_are_rejected(self):
        changes = [
            ("CCO", 2, "SetAtomicNum", 16),
            ("CCO", 0, "SetIsotope", 13),
            ("[Na+]", 0, "SetFormalCharge", 0),
        ]
        for smiles, index, operation, value in changes:
            with self.subTest(operation=operation):
                output = worker_output(smiles)
                verify(output)
                molecule = Chem.MolFromMolBlock(output["molfile"], removeHs=False)
                getattr(molecule.GetAtomWithIdx(index), operation)(value)
                output["molfile"] = Chem.MolToMolBlock(molecule)
                self.assertIsNotNone(Chem.MolFromMolBlock(output["molfile"], removeHs=False))
                with self.assertRaises(AssertionError):
                    verify(output)

    def test_specified_double_bond_configuration_cannot_flip(self):
        output = worker_output("F/C=C/F")
        verify(output)
        output["smiles"] = "F/C=C\\F"
        with self.assertRaises(AssertionError):
            verify(output)

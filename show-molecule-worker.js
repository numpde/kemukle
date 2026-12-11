import { ConformerGenerator, Molecule, Resources } from
  "https://cdn.jsdelivr.net/npm/openchemlib@9.26.0/dist/openchemlib.js";
import { atomTokens, mappedSmiles } from "./show-smiles.js";

self.onmessage = async ({ data: { smiles, view } }) => {
  let molecule;
  let tokens;
  let formula;
  let identity;
  try {
    tokens = atomTokens(smiles);
    molecule = Molecule.fromSmiles(smiles, { noCoordinates: true });
    if (!molecule.getAllAtoms()) throw new Error("SMILES contains no atoms");
    if (view === "2d") {
      self.postMessage({});
      return;
    }
  } catch (error) {
    self.postMessage({ error: error.unsupportedSmiles ? "unsupported" : "invalid", details: error.message });
    return;
  }

  try {
    formula = molecule.getMolecularFormula().formula;
    molecule = Molecule.fromSmiles(mappedSmiles(smiles, tokens, Molecule), { noCoordinates: true });
    if (!molecule.getAllAtoms()) throw new Error("Source mapping produced no atoms");
    if (molecule.getMolecularFormula().formula !== formula) {
      throw new Error("Source mapping changed the molecular formula");
    }
    identity = chemicalIdentity(molecule);
  } catch (error) {
    self.postMessage({ error: "mapping", details: error.message });
    return;
  }

  try {
    await Resources.registerFromUrl(
      "https://cdn.jsdelivr.net/npm/openchemlib@9.26.0/dist/resources.json",
    );
  } catch (error) {
    self.postMessage({ error: "load", details: String(error) });
    return;
  }

  try {
    const generator = new ConformerGenerator(42);
    if (!generator.initializeConformers(molecule)) throw new Error("Conformer initialization failed");
    const conformer = generator.getNextConformerAsMolecule(molecule);
    if (!conformer) throw new Error("No conformer could be generated");
    if (conformer.getMolecularFormula().formula !== formula) throw new Error("Conformer generation changed the molecular formula");
    assertChemicalIdentity(identity, chemicalIdentity(conformer));
    const atomSources = Array.from({ length: conformer.getAllAtoms() }, (_, atom) => {
      let token = conformer.getAtomMapNo(atom) - 1;
      const hydrogen = token < 0 && conformer.getAtomicNo(atom) === 1;
      if (hydrogen && conformer.getAllConnAtoms(atom) === 1) {
        token = conformer.getAtomMapNo(conformer.getConnAtom(atom, 0)) - 1;
      }
      if (!tokens[token]) throw new Error("Generated atom has no source SMILES token");
      return { token, hydrogen };
    });
    if (atomSources.filter((source) => !source.hydrogen).length !== tokens.length) {
      throw new Error("Source atom identity was lost during conformer generation");
    }
    self.postMessage({ molfile: conformer.toMolfile(), atomSources });
  } catch (error) {
    self.postMessage({ error: error.stereochemistry ? "stereochemistry" : "generation", details: String(error) });
  }
};

function chemicalIdentity(molecule) {
  molecule.ensureHelperArrays(Molecule.cHelperCIP);
  const atoms = new Map();
  for (let atom = 0; atom < molecule.getAllAtoms(); atom++) {
    const source = molecule.getAtomMapNo(atom);
    if (!source) continue;
    if (atoms.has(source)) throw new Error("Duplicate source atom identity");
    atoms.set(source, {
      element: molecule.getAtomicNo(atom),
      isotope: molecule.getAtomMass(atom),
      charge: molecule.getAtomCharge(atom),
      radical: molecule.getAtomRadical(atom),
      hydrogens: molecule.getAllHydrogens(atom),
      stereo: molecule.getAtomCIPParity(atom),
    });
  }
  const bonds = new Map();
  for (let bond = 0; bond < molecule.getAllBonds(); bond++) {
    const a = molecule.getAtomMapNo(molecule.getBondAtom(0, bond));
    const b = molecule.getAtomMapNo(molecule.getBondAtom(1, bond));
    if (!a || !b) continue;
    bonds.set([Math.min(a, b), Math.max(a, b)].join(":"), {
      order: molecule.isAromaticBond(bond) ? "aromatic" : molecule.getBondOrder(bond),
      stereo: molecule.getBondCIPParity(bond),
    });
  }
  return { atoms, bonds };
}

function assertChemicalIdentity(expected, actual) {
  if (expected.atoms.size !== actual.atoms.size || expected.bonds.size !== actual.bonds.size) {
    throw new Error("Conformer generation changed source connectivity");
  }
  for (const [source, atom] of expected.atoms) {
    const result = actual.atoms.get(source);
    if (!result || ["element", "isotope", "charge", "radical", "hydrogens"].some((key) => atom[key] !== result[key])) {
      throw new Error("Conformer generation changed a source atom");
    }
    assertStereo(atom.stereo, result.stereo);
  }
  for (const [source, bond] of expected.bonds) {
    const result = actual.bonds.get(source);
    if (!result || bond.order !== result.order) throw new Error("Conformer generation changed a source bond");
    assertStereo(bond.stereo, result.stereo);
  }
}

function assertStereo(expected, actual) {
  if ((expected === 1 || expected === 2) && expected !== actual) {
    const error = new Error("Conformer generation changed specified stereochemistry");
    error.stereochemistry = true;
    throw error;
  }
}

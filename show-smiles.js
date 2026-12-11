export function atomTokens(smiles) {
  const tokens = [];
  const atomPattern = /Cl|Br|[BCNOPSFIbcnops*]/y;
  for (let offset = 0; offset < smiles.length;) {
    if (/\s/.test(smiles[offset]) || smiles[offset] === "|") {
      throw unsupportedSmiles("Enter one molecular SMILES string without a name or extension.");
    }
    if (smiles[offset] === "[") {
      const end = smiles.indexOf("]", offset) + 1;
      if (!end) throw new Error("Unclosed atom bracket");
      const text = smiles.slice(offset, end);
      const match = /^\[\d*([A-Z][a-z]?|se|as|[bcnops]|\*)/.exec(text);
      if (!match) throw new Error("Unrecognized bracket atom");
      tokens.push({ start: offset, end, text, element: normalizeElement(match[1]), bracket: true });
      offset = end;
      continue;
    }
    atomPattern.lastIndex = offset;
    const match = atomPattern.exec(smiles);
    if (match) {
      tokens.push({ start: offset, end: offset + match[0].length, text: match[0], element: normalizeElement(match[0]), bracket: false });
      offset += match[0].length;
    } else {
      if (!/[-=#$:\/\\().%0-9]/.test(smiles[offset])) {
        throw unsupportedSmiles("Unsupported SMILES character: " + smiles[offset] + ".");
      }
      offset++;
    }
  }
  return tokens;
}

function unsupportedSmiles(message) {
  const error = new Error(message);
  error.unsupportedSmiles = true;
  return error;
}

function normalizeElement(element) {
  return element[0].toUpperCase() + element.slice(1).toLowerCase();
}

export function mappedSmiles(smiles, tokens, Molecule) {
  // Keep explicit H atoms in source order in this reference parse only. Ordinary
  // hydrogens are otherwise moved or removed before their source index is known.
  const referenceSmiles = smiles.replace(/\[(?:0)?H(?=[^a-z])/g, "[2H");
  const reference = Molecule.fromSmiles(referenceSmiles, { noCoordinates: true, noStereo: true });
  if (reference.getAllAtoms() !== tokens.length) throw mappingError("Source atom count changed during parsing");
  let mapped = "";
  let offset = 0;
  tokens.forEach((token, index) => {
    const element = reference.getAtomicNo(index) === 1 ? "H" : reference.getAtomLabel(index);
    if (element !== token.element) throw mappingError("Source atom order changed during parsing");
    mapped += smiles.slice(offset, token.start);
    if (token.bracket) {
      mapped += token.text.replace(/:\d+(?=\]$)/, "").slice(0, -1) + ":" + (index + 1) + "]";
    } else {
      const count = reference.getImplicitHydrogens(index);
      const hydrogen = count ? "H" + (count > 1 ? count : "") : "";
      mapped += "[" + token.text + hydrogen + ":" + (index + 1) + "]";
    }
    offset = token.end;
  });
  return mapped + smiles.slice(offset);
}

function mappingError(message) {
  const error = new Error(message);
  error.atomMapping = true;
  return error;
}

export function twoDimensionalAtoms(drawer, tokens) {
  const svgDrawer = drawer.svgDrawer;
  const vertices = svgDrawer.preprocessor.graph.vertices;
  const box = svgDrawer.svgWrapper.svg.viewBox.baseVal;
  const sources = [];
  let cursor = 0;
  vertices.forEach((vertex) => {
    if (vertex.value.element === "H" && !vertex.value.bracket) {
      sources.push({ ...sources[vertex.parentVertexId], hydrogen: true });
    } else {
      const token = tokens[cursor];
      if (!token || token.element !== vertex.value.element) throw new Error("2D atom order did not match the source SMILES");
      sources.push({ token: cursor++, hydrogen: false });
    }
  });
  if (cursor !== tokens.length) throw new Error("2D atom count did not match the source SMILES");
  return vertices.filter((vertex) => vertex.value.isDrawn).map((vertex) => ({
    source: sources[vertex.id],
    x: 100 * (vertex.position.x - box.x) / box.width,
    y: 100 * (vertex.position.y - box.y) / box.height,
  }));
}

export function sourceSelection(token, hydrogen) {
  if (hydrogen && token.bracket) {
    const match = /^\[\d*(?:[A-Z][a-z]?|se|as|[bcnops]|\*)(?:@(?:TH|AL|SP|TB|OH)\d{1,2}|@@?)?(H\d*)/.exec(token.text);
    if (match) return { start: token.start + match[0].length - match[1].length, end: token.start + match[0].length, implicit: false };
  }
  return { start: token.start, end: token.end, implicit: hydrogen };
}

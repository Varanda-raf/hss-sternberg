export const TRACES_SYMBOLES = {
  s01: "M5 18L10 8L23 8L27 15 M14 8V15L21 22L28 22 M21 22V27",
  s02: "M5 9H13L20 19L28 19 M13 9V21L7 27 M20 19L22 26",
  s03: "M4 20H12L21 7L28 7 M12 20L19 27H26 M21 7V15",
  s04: "M6 6V12L15 21H27 M15 21V27 M15 21L23 11H28",
  s05: "M5 16L13 7L25 9V17 M13 7V19L21 25 M8 23L13 19",
  s06: "M5 25L9 15L20 15L27 7 M9 15V6 M20 15L24 25H28",
  s07: "M5 8L11 16H23L28 23 M11 16L5 24 M23 16V6",
  s08: "M7 7H20L28 15 M11 7V18L18 26H26 M18 26V18",
  s09: "M5 13L11 6L20 15H28 M20 15L12 26H6 M20 15V25",
  s10: "M4 21H15L23 11V5 M15 21L21 27H28 M10 21V12L16 7",
};

export const STIMULI = {
  digits: [..."0123456789"],
  symbols: Object.keys(TRACES_SYMBOLES),
};

const LONGUEURS_SERIES = [1, 2, 3, 4, 5, 6];
const NOMBRE_BLOCS_TEST = 3;

export function melanger(valeurs) {
  const elements = [...valeurs];
  for (let indice = elements.length - 1; indice > 0; indice -= 1) {
    const autreIndice = Math.floor(Math.random() * (indice + 1));
    [elements[indice], elements[autreIndice]] = [elements[autreIndice], elements[indice]];
  }
  return elements;
}

function construireEssai(type, longueur, positionCible) {
  const elementsMelanges = melanger(STIMULI[type]);
  const ciblePresente = positionCible !== null;
  return {
    sequence: elementsMelanges.slice(0, longueur),
    probe: elementsMelanges[ciblePresente ? positionCible : longueur],
    targetPresent: ciblePresente,
  };
}

export function construireBlocs(type) {
  const positions = LONGUEURS_SERIES.map(longueur => melanger(Array.from({ length: longueur }, (_, indice) => indice)));
  const entrainement = {
    phase: "practice",
    number: 0,
    trials: melanger([construireEssai(type, 2, Math.floor(Math.random() * 2)), construireEssai(type, 4, null)]),
  };
  const blocsTest = Array.from({ length: NOMBRE_BLOCS_TEST }, (_, indiceBloc) => {
    const essais = [];
    for (const [indiceLongueur, longueur] of LONGUEURS_SERIES.entries()) {
      const positionCible = positions[indiceLongueur][indiceBloc % longueur];
      essais.push(construireEssai(type, longueur, positionCible), construireEssai(type, longueur, null));
    }
    return { phase: "test", number: indiceBloc + 1, trials: melanger(essais) };
  });
  return [entrainement, ...blocsTest];
}

// Les anciens noms d’export restent utilisables par les versions précédentes.
export { construireBlocs as makeBlocks, melanger as shuffled, TRACES_SYMBOLES as SYMBOL_PATHS };

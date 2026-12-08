export const DIMENSIONS = [
  {
    kind: "severity",
    title: "Severity",
    blurb: "How bad it is if this reaches someone. A higher rank means a worse impact.",
  },
  {
    kind: "occurrence",
    title: "Occurrence",
    blurb: "How often the cause is expected. A higher rank means it happens more often.",
  },
  {
    kind: "detectability",
    title: "Detectability",
    blurb: "How hard it is to catch in time. A higher rank means it is harder to detect.",
  },
];

const KIND_ORDER = ["severity", "occurrence", "detectability"];

export const NAME_MAX = 32;
export const DESCRIPTION_MAX = 64;
export const MATRIX_NAME_MAX = 80;

export function sortLevels(levels) {
  return [...levels].sort((left, right) => left.rank - right.rank || left.id - right.id);
}

export function levelsOf(levels, kind) {
  return sortLevels(levels.filter((level) => level.kind === kind));
}

export function missingDimensions(levels) {
  const present = new Set(levels.map((level) => level.kind));
  return KIND_ORDER.filter((kind) => !present.has(kind));
}

export function nextRank(levels) {
  const used = new Set(levels.map((level) => level.rank));
  for (let rank = 1; rank <= 100; rank += 1) {
    if (!used.has(rank)) return rank;
  }
  return null;
}

export function validateLevel(input, siblings) {
  const name = input.name.trim();
  const description = (input.description ?? "").trim();
  const errors = {};
  const rank = Number(input.rank);
  if (!Number.isInteger(rank) || rank < 1 || rank > 100) {
    errors.rank = "Rank must be a whole number from 1 to 100.";
  } else if (siblings.some((level) => level.rank === rank)) {
    errors.rank = "That rank is already used.";
  }
  if (!name) errors.name = "Name is required.";
  else if (name.length > NAME_MAX) errors.name = `Name must be ${NAME_MAX} characters or fewer.`;
  if (description.length > DESCRIPTION_MAX) {
    errors.description = `Description must be ${DESCRIPTION_MAX} characters or fewer.`;
  }
  return {
    ok: Object.keys(errors).length === 0,
    errors,
    value: { rank, name, description },
  };
}

function maxRank(levels, kind) {
  return levels.reduce((max, level) => (level.kind === kind ? Math.max(max, level.rank) : max), 0);
}

export function scaleMax(levels, mode) {
  const severity = maxRank(levels, "severity");
  const occurrence = maxRank(levels, "occurrence");
  if (mode === "criticality") return severity * occurrence;
  return severity * occurrence * maxRank(levels, "detectability");
}

export const RISK_BANDS = ["Lowest", "Low", "Moderate", "High", "Highest"];

export function defaultBandThresholds(maxScore) {
  const max = Math.max(0, Math.floor(Number(maxScore) || 0));
  const thresholds = [0.2, 0.4, 0.6, 0.8, 1].map((ratio) => Math.min(max, Math.round(ratio * max)));
  for (let index = 1; index < thresholds.length; index += 1) {
    if (thresholds[index] < thresholds[index - 1]) thresholds[index] = thresholds[index - 1];
  }
  thresholds[thresholds.length - 1] = max;
  return thresholds;
}

export function validateBandThresholds(inputs, maxScore) {
  const fieldErrors = {};
  const values = [];
  const max = Math.max(0, Math.floor(Number(maxScore) || 0));
  inputs.forEach((input, index) => {
    const text = String(input ?? "").trim();
    if (!/^\d+$/.test(text) || Number(text) > max) {
      fieldErrors[index] = `${RISK_BANDS[index]} must be a whole number from 0 to ${max}.`;
      values.push(null);
      return;
    }
    values.push(Number(text));
  });
  for (let index = 1; index < values.length; index += 1) {
    if (values[index] === null || values[index - 1] === null) continue;
    if (values[index] < values[index - 1]) {
      fieldErrors[index] = `${RISK_BANDS[index]} cannot have a lower threshold than ${RISK_BANDS[index - 1]}.`;
    }
  }
  const errors = Object.keys(fieldErrors)
    .map(Number)
    .sort((left, right) => left - right)
    .map((index) => fieldErrors[index]);
  return { ok: errors.length === 0, errors, fieldErrors, values };
}

export function heatBand(score, maxScore, thresholds = null) {
  if (!maxScore || score === null || score === undefined) return 0;
  if (Array.isArray(thresholds) && thresholds.length === RISK_BANDS.length) {
    const index = thresholds.findIndex((limit) => score <= limit);
    return index === -1 ? RISK_BANDS.length - 1 : index;
  }
  const ratio = score / maxScore;
  if (ratio <= 0.2) return 0;
  if (ratio <= 0.4) return 1;
  if (ratio <= 0.6) return 2;
  if (ratio <= 0.8) return 3;
  return 4;
}

function csvField(value) {
  const text = String(value ?? "");
  if (/[",\r\n]/.test(text)) return `"${text.replaceAll('"', '""')}"`;
  return text;
}

function levelLabel(level) {
  if (!level) return "Missing record";
  return `${level.rank} ${level.name}`;
}

export function buildRiskCsv(levels, criticalities, risks, thresholds = null) {
  const grouped = buildRiskGroups(levels, criticalities, risks);
  const lines = [["Severity", "Occurrence", "Detectability", "Riskiness"].map(csvField).join(",")];
  for (const group of grouped.groups) {
    for (const combination of group.combinations) {
      for (const cell of combination.cells) {
        if (!cell.record || cell.score === null || cell.score === undefined) continue;
        lines.push(
          [
            levelLabel(combination.severity),
            levelLabel(combination.occurrence),
            levelLabel(cell.detectability),
            RISK_BANDS[heatBand(cell.score, grouped.maxScore, thresholds)],
          ]
            .map(csvField)
            .join(","),
        );
      }
    }
  }
  return `${lines.join("\r\n")}\r\n`;
}

export function buildCriticalityGrid(levels, criticalities) {
  const severities = levelsOf(levels, "severity");
  const occurrences = levelsOf(levels, "occurrence");
  const byPair = new Map(criticalities.map((record) => [`${record.severity_id}:${record.occurrence_id}`, record]));
  return {
    severities,
    occurrences,
    maxScore: scaleMax(levels, "criticality"),
    rows: severities.map((severity) => ({
      severity,
      cells: occurrences.map((occurrence) => {
        const record = byPair.get(`${severity.id}:${occurrence.id}`) ?? null;
        return { occurrence, record, score: record ? record.score : null };
      }),
    })),
  };
}

export function buildRiskGrid(levels, criticalities, risks) {
  const severityById = new Map(levelsOf(levels, "severity").map((level) => [level.id, level]));
  const occurrenceById = new Map(levelsOf(levels, "occurrence").map((level) => [level.id, level]));
  const detectabilities = levelsOf(levels, "detectability");
  const byCell = new Map(risks.map((record) => [`${record.criticality_id}:${record.detectability_id}`, record]));
  const rows = [...criticalities].sort((left, right) => {
    const leftSeverity = severityById.get(left.severity_id)?.rank ?? 0;
    const rightSeverity = severityById.get(right.severity_id)?.rank ?? 0;
    const leftOccurrence = occurrenceById.get(left.occurrence_id)?.rank ?? 0;
    const rightOccurrence = occurrenceById.get(right.occurrence_id)?.rank ?? 0;
    return leftSeverity - rightSeverity || leftOccurrence - rightOccurrence || left.id - right.id;
  });
  return {
    detectabilities,
    maxScore: scaleMax(levels, "risk"),
    rows: rows.map((criticality) => ({
      criticality,
      severity: severityById.get(criticality.severity_id) ?? null,
      occurrence: occurrenceById.get(criticality.occurrence_id) ?? null,
      cells: detectabilities.map((detectability) => {
        const record = byCell.get(`${criticality.id}:${detectability.id}`) ?? null;
        return { detectability, record, score: record ? record.score : null };
      }),
    })),
  };
}

export function buildRiskGroups(levels, criticalities, risks) {
  const grid = buildRiskGrid(levels, criticalities, risks);
  const groups = [];
  for (const row of grid.rows) {
    const score = row.criticality.score;
    let group = groups.find((item) => item.score === score);
    if (!group) {
      group = { score, combinations: [] };
      groups.push(group);
    }
    group.combinations.push(row);
  }
  groups.sort((left, right) => left.score - right.score);
  for (const group of groups) {
    group.cells = grid.detectabilities.map((detectability, index) => {
      const cells = group.combinations.map((combination) => combination.cells[index]);
      const records = cells.map((cell) => cell.record).filter(Boolean);
      const scores = [...new Set(records.map((record) => record.score))];
      const complete = cells.every((cell) => cell.record);
      return {
        detectability,
        records,
        score: complete && scores.length === 1 ? scores[0] : null,
      };
    });
  }
  return {
    detectabilities: grid.detectabilities,
    maxScore: grid.maxScore,
    groups,
  };
}

export function blankDraft(levels) {
  const rank = nextRank(levels);
  return { rank: rank === null ? "" : String(rank), name: "", description: "" };
}

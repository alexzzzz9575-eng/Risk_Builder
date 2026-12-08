import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  blankDraft,
  buildCriticalityGrid,
  buildRiskCsv,
  buildRiskGrid,
  buildRiskGroups,
  defaultBandThresholds,
  heatBand,
  validateBandThresholds,
  missingDimensions,
  nextRank,
  validateLevel,
} from "./matrixState.js";

describe("level drafts", () => {
  it("suggests the lowest unused rank and validates a level before it is saved", () => {
    const levels = [
      { id: 1, kind: "severity", rank: 1, name: "Minor" },
      { id: 2, kind: "severity", rank: 4, name: "Major" },
    ];
    assert.equal(nextRank(levels), 2);
    assert.deepEqual(blankDraft(levels), { rank: "2", name: "", description: "" });

    const valid = validateLevel({ rank: "2", name: "  Moderate  ", description: " Limited harm " }, levels);
    assert.equal(valid.ok, true);
    assert.deepEqual(valid.value, { rank: 2, name: "Moderate", description: "Limited harm" });

    assert.equal(validateLevel({ rank: "4", name: "Major" }, levels).errors.rank, "That rank is already used.");
    assert.equal(validateLevel({ rank: "1.5", name: "Major" }, []).errors.rank.includes("whole number"), true);
    assert.equal(validateLevel({ rank: "3", name: "   " }, []).errors.name, "Name is required.");
    assert.equal(validateLevel({ rank: "3", name: "n".repeat(32), description: "d".repeat(64) }, []).ok, true);
    assert.equal(
      validateLevel({ rank: "3", name: "n".repeat(33) }, []).errors.name,
      "Name must be 32 characters or fewer.",
    );
    assert.equal(
      validateLevel({ rank: "3", name: "Major", description: "d".repeat(65) }, []).errors.description,
      "Description must be 64 characters or fewer.",
    );
  });

  it("names the dimensions that still have no levels", () => {
    assert.deepEqual(missingDimensions([]), ["severity", "occurrence", "detectability"]);
    assert.deepEqual(missingDimensions([{ kind: "severity" }, { kind: "detectability" }]), ["occurrence"]);
  });
});

describe("matrix grids", () => {
  const levels = [
    { id: 10, kind: "severity", rank: 2, name: "Major" },
    { id: 11, kind: "severity", rank: 1, name: "Minor" },
    { id: 20, kind: "occurrence", rank: 4, name: "Frequent" },
    { id: 21, kind: "occurrence", rank: 1, name: "Remote" },
    { id: 30, kind: "detectability", rank: 5, name: "Almost impossible" },
    { id: 31, kind: "detectability", rank: 1, name: "Almost certain" },
  ];

  it("places criticality scores by severity and occurrence, lowest rank first", () => {
    const grid = buildCriticalityGrid(levels, [
      { id: 2, severity_id: 10, occurrence_id: 21, score: 2 },
      { id: 4, severity_id: 10, occurrence_id: 20, score: 8 },
      { id: 1, severity_id: 11, occurrence_id: 21, score: 1 },
      { id: 3, severity_id: 11, occurrence_id: 20, score: 4 },
    ]);
    assert.deepEqual(
      grid.rows.map((row) => [row.severity.name, row.cells.map((cell) => cell.score)]),
      [
        ["Minor", [1, 4]],
        ["Major", [2, 8]],
      ]
    );
    assert.deepEqual(
      grid.occurrences.map((level) => level.name),
      ["Remote", "Frequent"]
    );
    assert.equal(grid.rows[0].cells[1].record.id, 3);
    assert.equal(grid.maxScore, 8);
  });

  it("collapses severity and occurrence into criticality rows", () => {
    const criticalities = [
      { id: 9, severity_id: 10, occurrence_id: 20, score: 8 },
      { id: 7, severity_id: 11, occurrence_id: 21, score: 1 },
    ];
    const risks = [
      { id: 70, criticality_id: 7, detectability_id: 31, severity_id: 11, occurrence_id: 21, score: 1 },
      { id: 75, criticality_id: 7, detectability_id: 30, severity_id: 11, occurrence_id: 21, score: 5 },
      { id: 90, criticality_id: 9, detectability_id: 30, severity_id: 10, occurrence_id: 20, score: 40 },
      { id: 91, criticality_id: 9, detectability_id: 31, severity_id: 10, occurrence_id: 20, score: 8 },
    ];
    const grid = buildRiskGrid(levels, criticalities, risks);
    assert.deepEqual(
      grid.detectabilities.map((level) => level.name),
      ["Almost certain", "Almost impossible"]
    );
    assert.deepEqual(
      grid.rows.map((row) => [row.severity.name, row.occurrence.name, row.criticality.id, row.cells.map((cell) => cell.score)]),
      [
        ["Minor", "Remote", 7, [1, 5]],
        ["Major", "Frequent", 9, [8, 40]],
      ]
    );
    assert.equal(grid.rows[1].cells[1].record.id, 90);
    assert.equal(grid.maxScore, 40);
  });

  it("nests severity and occurrence combinations under each criticality score", () => {
    const scale = [
      { id: 1, kind: "severity", rank: 1, name: "Minor" },
      { id: 2, kind: "severity", rank: 2, name: "Major" },
      { id: 10, kind: "occurrence", rank: 2, name: "Low" },
      { id: 11, kind: "occurrence", rank: 4, name: "Frequent" },
      { id: 20, kind: "detectability", rank: 1, name: "Easy" },
      { id: 21, kind: "detectability", rank: 3, name: "Hard" },
    ];
    const criticalities = [
      { id: 1, severity_id: 1, occurrence_id: 10, score: 2 },
      { id: 2, severity_id: 2, occurrence_id: 10, score: 4 },
      { id: 3, severity_id: 1, occurrence_id: 11, score: 4 },
    ];
    const risks = criticalities.flatMap((criticality) =>
      [
        [20, 1],
        [21, 3],
      ].map(([detectabilityId, rank]) => ({
        id: criticality.id * 10 + detectabilityId,
        criticality_id: criticality.id,
        detectability_id: detectabilityId,
        severity_id: criticality.severity_id,
        occurrence_id: criticality.occurrence_id,
        score: criticality.score * rank,
      })),
    );
    const grouped = buildRiskGroups(scale, criticalities, risks);
    assert.deepEqual(
      grouped.groups.map((group) => group.score),
      [2, 4],
    );
    assert.deepEqual(
      grouped.groups[1].combinations.map((row) => [row.severity.name, row.occurrence.name]),
      [
        ["Minor", "Frequent"],
        ["Major", "Low"],
      ],
    );
    assert.deepEqual(
      grouped.groups[1].cells.map((cell) => [cell.score, cell.records.length]),
      [
        [4, 2],
        [12, 2],
      ],
    );
    assert.equal(grouped.groups[0].cells[0].records[0].id, 30);
  });

  it("lists every risk in matrix order with its color band", () => {
    const scale = [
      { id: 1, kind: "severity", rank: 1, name: "Minor" },
      { id: 2, kind: "severity", rank: 2, name: "Major" },
      { id: 10, kind: "occurrence", rank: 2, name: "Low" },
      { id: 11, kind: "occurrence", rank: 4, name: "Frequent" },
      { id: 20, kind: "detectability", rank: 1, name: "Easy" },
      { id: 21, kind: "detectability", rank: 3, name: "Hard" },
    ];
    const criticalities = [
      { id: 1, severity_id: 1, occurrence_id: 10, score: 2 },
      { id: 2, severity_id: 2, occurrence_id: 10, score: 4 },
      { id: 3, severity_id: 1, occurrence_id: 11, score: 4 },
    ];
    const risks = criticalities.flatMap((criticality) =>
      [
        [20, 1],
        [21, 3],
      ].map(([detectabilityId, rank]) => ({
        id: criticality.id * 10 + detectabilityId,
        criticality_id: criticality.id,
        detectability_id: detectabilityId,
        severity_id: criticality.severity_id,
        occurrence_id: criticality.occurrence_id,
        score: criticality.score * rank,
      })),
    );
    const csv = buildRiskCsv(scale, criticalities, risks);
    assert.equal(
      csv,
      [
        "Severity,Occurrence,Detectability,Riskiness",
        "1 Minor,2 Low,1 Easy,Lowest",
        "1 Minor,2 Low,3 Hard,Low",
        "1 Minor,4 Frequent,1 Easy,Lowest",
        "1 Minor,4 Frequent,3 Hard,Moderate",
        "2 Major,2 Low,1 Easy,Lowest",
        "2 Major,2 Low,3 Hard,Moderate",
        "",
      ].join("\r\n"),
    );
  });

  it("quotes a level name that contains a comma", () => {
    const levels = [
      { id: 1, kind: "severity", rank: 1, name: "Minor, local" },
      { id: 10, kind: "occurrence", rank: 1, name: "Remote" },
      { id: 20, kind: "detectability", rank: 1, name: "Easy" },
    ];
    const criticalities = [{ id: 1, severity_id: 1, occurrence_id: 10, score: 1 }];
    const risks = [
      {
        id: 1,
        criticality_id: 1,
        detectability_id: 20,
        severity_id: 1,
        occurrence_id: 10,
        score: 1,
      },
    ];
    assert.equal(
      buildRiskCsv(levels, criticalities, risks),
      ['Severity,Occurrence,Detectability,Riskiness', '"1 Minor, local",1 Remote,1 Easy,Highest', ""].join("\r\n"),
    );
  });

  it("leaves a cell empty when that combination has not been computed", () => {
    const grid = buildCriticalityGrid(levels, []);
    assert.equal(grid.rows[0].cells[0].score, null);
    assert.equal(grid.rows[0].cells[0].record, null);
  });
});

describe("heat scale", () => {
  it("bands scores against the highest product on the scale", () => {
    assert.equal(heatBand(1, 125), 0);
    assert.equal(heatBand(25, 125), 0);
    assert.equal(heatBand(26, 125), 1);
    assert.equal(heatBand(50, 125), 1);
    assert.equal(heatBand(51, 125), 2);
    assert.equal(heatBand(75, 125), 2);
    assert.equal(heatBand(76, 125), 3);
    assert.equal(heatBand(100, 125), 3);
    assert.equal(heatBand(101, 125), 4);
    assert.equal(heatBand(125, 125), 4);
    assert.equal(heatBand(null, 125), 0);
    assert.equal(heatBand(5, 0), 0);
  });

  it("uses saved thresholds and rejects a higher band with a lower cutoff", () => {
    assert.deepEqual(defaultBandThresholds(125), [25, 50, 75, 100, 125]);
    const thresholds = [10, 20, 40, 80, 125];
    assert.equal(heatBand(10, 125, thresholds), 0);
    assert.equal(heatBand(11, 125, thresholds), 1);
    assert.equal(heatBand(80, 125, thresholds), 3);
    assert.equal(heatBand(81, 125, thresholds), 4);

    const valid = validateBandThresholds(["10", "20", "40", "80", "125"], 125);
    assert.equal(valid.ok, true);
    assert.deepEqual(valid.values, thresholds);

    const reversed = validateBandThresholds(["10", "20", "90", "40", "125"], 125);
    assert.equal(reversed.ok, false);
    assert.equal(reversed.fieldErrors[3], "High cannot have a lower threshold than Moderate.");

    const above = validateBandThresholds(["10", "20", "40", "80", "126"], 125);
    assert.equal(above.ok, false);
    assert.equal(above.fieldErrors[4], "Highest must be a whole number from 0 to 125.");

    const blank = validateBandThresholds(["10", "", "40", "80", "125"], 125);
    assert.equal(blank.ok, false);
    assert.equal(blank.fieldErrors[1], "Low must be a whole number from 0 to 125.");
  });
});

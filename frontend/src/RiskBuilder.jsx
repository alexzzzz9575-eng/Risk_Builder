import { useEffect, useMemo, useRef, useState } from "react";
import {
  createRiskRecord,
  fetchAssessments,
  fetchMatrices,
  fetchMatrixLevels,
  fetchRiskRecords,
  updateRiskRecord,
} from "./api.js";
import PageNav from "./PageNav.jsx";

const RISK_NAME_MAX = 80;
const RISK_DESCRIPTION_MAX = 2000;

function failureMessage(error, fallback) {
  if (error?.name === "TypeError") return "Cannot reach the risk matrix service.";
  return error?.message || fallback;
}

function riskCount(count) {
  if (count === 1) return "1 risk record";
  return `${count} risk records`;
}

function assessmentLabel(assessment) {
  const description = assessment.description.trim();
  return description || assessment.id;
}

function levelScores(levels, severityId, occurrenceId, detectabilityId) {
  const severity = levels.find((level) => level.id === severityId);
  const occurrence = levels.find((level) => level.id === occurrenceId);
  const detectability = levels.find((level) => level.id === detectabilityId);
  const criticality = severity && occurrence ? severity.rank * occurrence.rank : null;
  const riskScore = criticality != null && detectability ? criticality * detectability.rank : null;
  return { criticality, risk_score: riskScore };
}

export default function RiskBuilder() {
  const [assessments, setAssessments] = useState([]);
  const [matrices, setMatrices] = useState([]);
  const [assessmentId, setAssessmentId] = useState("");
  const [levels, setLevels] = useState([]);
  const [records, setRecords] = useState([]);
  const [drafts, setDrafts] = useState({});
  const [online, setOnline] = useState(false);
  const [checked, setChecked] = useState(false);
  const [creating, setCreating] = useState(false);
  const [savingId, setSavingId] = useState(null);
  const [error, setError] = useState("");
  const [focusId, setFocusId] = useState(null);
  const focusRef = useRef(null);

  const selected = assessments.find((assessment) => assessment.id === assessmentId) ?? null;
  const matrixName = matrices.find((matrix) => matrix.id === selected?.risk_matrix_id)?.name ?? "";

  useEffect(() => {
    document.title = "Risk Builder";
  }, []);

  useEffect(() => {
    let active = true;
    Promise.all([fetchAssessments(), fetchMatrices()])
      .then(([nextAssessments, nextMatrices]) => {
        if (!active) return;
        setAssessments(nextAssessments);
        setMatrices(nextMatrices);
        setOnline(true);
        setChecked(true);
      })
      .catch((caught) => {
        if (!active) return;
        setOnline(false);
        setChecked(true);
        setError(failureMessage(caught, "Could not load risk assessments."));
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!assessmentId) {
      setRecords([]);
      setLevels([]);
      return undefined;
    }
    let active = true;
    const matrixId = selected?.risk_matrix_id ?? "";
    const loads = [fetchRiskRecords(assessmentId)];
    if (matrixId) loads.push(fetchMatrixLevels(matrixId));
    Promise.all(loads)
      .then(([nextRecords, nextLevels]) => {
        if (!active) return;
        setRecords(nextRecords);
        setLevels(nextLevels ?? []);
        setOnline(true);
      })
      .catch((caught) => {
        if (!active) return;
        setError(failureMessage(caught, "Could not load risk records."));
      });
    return () => {
      active = false;
    };
  }, [assessmentId, selected?.risk_matrix_id]);

  useEffect(() => {
    focusRef.current?.focus();
  }, [focusId]);

  const levelsByKind = useMemo(
    () => ({
      severity: levels.filter((level) => level.kind === "severity"),
      occurrence: levels.filter((level) => level.kind === "occurrence"),
      detectability: levels.filter((level) => level.kind === "detectability"),
    }),
    [levels],
  );

  async function onCreate() {
    if (!assessmentId) return;
    setCreating(true);
    setError("");
    try {
      const created = await createRiskRecord(assessmentId, {});
      const next = await fetchRiskRecords(assessmentId);
      setRecords(next);
      setOnline(true);
      setFocusId(created.id);
    } catch (caught) {
      setError(failureMessage(caught, "Could not create that risk record."));
    } finally {
      setCreating(false);
    }
  }

  async function saveRecord(row, patch) {
    setSavingId(row.id);
    setError("");
    const scored = levelScores(
      levels,
      patch.severity_id === undefined ? row.severity_id : patch.severity_id,
      patch.occurrence_id === undefined ? row.occurrence_id : patch.occurrence_id,
      patch.detectability_id === undefined ? row.detectability_id : patch.detectability_id,
    );
    setRecords((current) =>
      current.map((item) => (item.id === row.id ? { ...item, ...patch, ...scored } : item)),
    );
    try {
      const saved = await updateRiskRecord(row.id, patch);
      setRecords((current) => current.map((item) => (item.id === saved.id ? saved : item)));
      setOnline(true);
    } catch (caught) {
      setRecords((current) => current.map((item) => (item.id === row.id ? row : item)));
      const message = failureMessage(caught, "Could not save that risk record.");
      if (caught?.name === "TypeError" || message.includes("PostgreSQL")) setOnline(false);
      setError(message);
    } finally {
      setSavingId(null);
    }
  }

  function onDraft(id, field, value) {
    setDrafts((current) => ({ ...current, [id]: { ...current[id], [field]: value } }));
  }

  function onTextBlur(row, field, value) {
    const next = value.trim();
    if (next === row[field]) {
      setDrafts((current) => {
        if (!current[row.id]) return current;
        const copy = { ...current[row.id] };
        delete copy[field];
        return { ...current, [row.id]: copy };
      });
      return;
    }
    saveRecord(row, { [field]: next });
  }

  function levelOptions(kind, selectedId) {
    const options = levelsByKind[kind];
    if (selectedId && !options.some((level) => level.id === selectedId)) {
      return [...options, { id: selectedId, rank: "", name: selectedId }];
    }
    return options;
  }

  return (
    <main className="page">
      <header className="masthead">
        <PageNav current="builder" />
        <p className={checked ? (online ? "status" : "status is-offline") : "status is-pending"}>
          <span className="dot" aria-hidden="true" />
          {!checked ? "Checking PostgreSQL…" : online ? "PostgreSQL connected" : "PostgreSQL offline"}
        </p>
        <h1>Risk Builder</h1>
        <p className="lede">
          Build risk records for one assessment. Severity, occurrence, and detectability come from that
          assessment&apos;s Risk Matrix. Criticality and the risk score fill in from those ranks.
        </p>
      </header>

      {error ? (
        <p className="banner" role="alert">
          {error}
        </p>
      ) : null}

      <section className="stage builder-stage" aria-label="Risk Builder">
        <div className="stage-head">
          <div>
            <h2>Risk Builder</h2>
            <p className="stage-note">{selected ? riskCount(records.length) : "Select a risk assessment."}</p>
          </div>
          <button
            type="button"
            className="plus-button"
            aria-label="Create risk record"
            onClick={onCreate}
            disabled={!selected || creating}
          >
            +
          </button>
        </div>

        <div className="field risk-picker">
          <label htmlFor="risk-assessment">Risk Assessment</label>
          <select
            id="risk-assessment"
            value={assessmentId}
            onChange={(event) => {
              setAssessmentId(event.target.value);
              setError("");
              setDrafts({});
            }}
            disabled={!checked || assessments.length === 0}
          >
            <option value="">Select a risk assessment</option>
            {assessments.map((assessment) => (
              <option key={assessment.id} value={assessment.id}>
                {assessmentLabel(assessment)}
              </option>
            ))}
          </select>
          {selected ? (
            <p className="stage-note">
              {matrixName ? `Risk Matrix: ${matrixName}` : "This assessment has no Risk Matrix linked."}
            </p>
          ) : null}
        </div>

        <div className="builder-scroll">
          <table className="builder-table risk-table">
            <thead>
              <tr>
                <th scope="col">Severity</th>
                <th scope="col">Occurrence</th>
                <th scope="col">Detectability</th>
                <th scope="col">Criticality</th>
                <th scope="col">Risk Score</th>
                <th scope="col">Name</th>
                <th scope="col">Description</th>
                <th scope="col">UUID</th>
              </tr>
            </thead>
            <tbody>
              {!selected || records.length === 0 ? (
                <tr>
                  <td className="builder-empty" colSpan={8}>
                    {selected ? "No risk records yet." : "Select a risk assessment."}
                  </td>
                </tr>
              ) : (
                records.map((row) => {
                  const busy = savingId === row.id;
                  const draft = drafts[row.id] ?? {};
                  return (
                    <tr key={row.id}>
                      {["severity", "occurrence", "detectability"].map((kind) => (
                        <td key={kind}>
                          <select
                            aria-label={`${kind[0].toUpperCase()}${kind.slice(1)} for ${row.id}`}
                            value={row[`${kind}_id`] ?? ""}
                            onChange={(event) => saveRecord(row, { [`${kind}_id`]: event.target.value || null })}
                            disabled={busy || !selected.risk_matrix_id}
                          >
                            <option value="">Select</option>
                            {levelOptions(kind, row[`${kind}_id`]).map((level) => (
                              <option key={level.id} value={level.id}>
                                {level.rank === "" ? level.name : `${level.rank} ${level.name}`}
                              </option>
                            ))}
                          </select>
                        </td>
                      ))}
                      <td className="risk-readonly">{row.criticality ?? "—"}</td>
                      <td className="risk-readonly">{row.risk_score ?? "—"}</td>
                      <td>
                        <input
                          ref={row.id === focusId ? focusRef : undefined}
                          aria-label={`Name for ${row.id}`}
                          value={draft.name ?? row.name}
                          maxLength={RISK_NAME_MAX}
                          onChange={(event) => onDraft(row.id, "name", event.target.value)}
                          onBlur={(event) => onTextBlur(row, "name", event.currentTarget.value)}
                          onKeyDown={(event) => {
                            if (event.key !== "Enter") return;
                            event.preventDefault();
                            onTextBlur(row, "name", event.currentTarget.value);
                          }}
                          disabled={busy}
                        />
                      </td>
                      <td>
                        <input
                          aria-label={`Description for ${row.id}`}
                          value={draft.description ?? row.description}
                          maxLength={RISK_DESCRIPTION_MAX}
                          onChange={(event) => onDraft(row.id, "description", event.target.value)}
                          onBlur={(event) => onTextBlur(row, "description", event.currentTarget.value)}
                          onKeyDown={(event) => {
                            if (event.key !== "Enter") return;
                            event.preventDefault();
                            onTextBlur(row, "description", event.currentTarget.value);
                          }}
                          disabled={busy}
                        />
                      </td>
                      <td className="builder-id">{row.id}</td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </section>
    </main>
  );
}

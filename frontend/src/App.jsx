import { Fragment, useEffect, useState } from "react";
import {
  computeMatrix,
  createLevel,
  deleteLevel,
  fetchHealth,
  fetchMatrices,
  fetchRiskDetail,
  fetchScoreGroup,
  fetchState,
  loadSample,
  loadSavedMatrix,
  saveMatrix,
  updateLevel,
} from "./api.js";
import PageNav from "./PageNav.jsx";
import {
  DIMENSIONS,
  blankDraft,
  buildRiskCsv,
  buildRiskGroups,
  defaultBandThresholds,
  heatBand,
  RISK_BANDS,
  scaleMax,
  validateBandThresholds,
  DESCRIPTION_MAX,
  levelsOf,
  MATRIX_NAME_MAX,
  missingDimensions,
  NAME_MAX,
  validateLevel,
} from "./matrixState.js";

const EMPTY = { levels: [], criticalities: [], risks: [] };

function criticalityScores(criticalities) {
  return [...new Set(criticalities.map((item) => item.score))].sort((left, right) => left - right);
}

function levelName(level) {
  if (!level) return "Missing record";
  return `${level.rank} ${level.name}`;
}

function failureMessage(error, fallback) {
  if (error?.name === "TypeError") return "Cannot reach the risk matrix service.";
  return error?.message || fallback;
}

export default function App() {
  const [state, setState] = useState(EMPTY);
  const [online, setOnline] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [expandedScores, setExpandedScores] = useState([]);
  const [selected, setSelected] = useState(null);
  const [pendingSample, setPendingSample] = useState(false);
  const [bandThresholds, setBandThresholds] = useState(null);
  const [thresholdsOpen, setThresholdsOpen] = useState(false);
  const [recordDetail, setRecordDetail] = useState(null);
  const [recordError, setRecordError] = useState("");
  const [recordLoading, setRecordLoading] = useState(false);
  const [matrixName, setMatrixName] = useState("");
  const [savedMatrices, setSavedMatrices] = useState([]);
  const [loadedMatrixId, setLoadedMatrixId] = useState("");

  useEffect(() => {
    document.title = "Risk Matrices";
  }, []);

  useEffect(() => {
    let active = true;
    fetchHealth()
      .then(() => {
        if (active) setOnline(true);
      })
      .catch(() => {
        if (active) setOnline(false);
      });
    fetchState()
      .then((next) => {
        if (active) setState(next);
      })
      .catch(() => {
        if (!active) return;
        setOnline(false);
        setError("Cannot reach the risk matrix service. Start the FastAPI server on port 8001.");
      });
    fetchMatrices()
      .then((rows) => {
        if (active) setSavedMatrices(rows);
      })
      .catch(() => {
        if (active) setSavedMatrices([]);
      });
    return () => {
      active = false;
    };
  }, []);

  async function saveLevel(work) {
    setBusy(true);
    setError("");
    try {
      const next = await work();
      setState(next);
      setSelected(null);
      setOnline(true);
      return next;
    } catch (caught) {
      if (caught?.name === "TypeError") setOnline(false);
      throw new Error(failureMessage(caught, "Could not save that level."));
    } finally {
      setBusy(false);
    }
  }

  async function onDelete(id) {
    setBusy(true);
    setError("");
    try {
      const next = await deleteLevel(id);
      setState(next);
      setSelected(null);
      setOnline(true);
    } catch (caught) {
      if (caught?.name === "TypeError") setOnline(false);
      setError(failureMessage(caught, "Could not delete that level."));
    } finally {
      setBusy(false);
    }
  }

  const riskMax = scaleMax(state.levels, "risk");

  useEffect(() => {
    if (!bandThresholds) return;
    if (!validateBandThresholds(bandThresholds.map(String), riskMax).ok) setBandThresholds(null);
  }, [bandThresholds, riskMax]);

  function onExport() {
    const csv = buildRiskCsv(state.levels, state.criticalities, state.risks, bandThresholds);
    downloadCsv("risk-matrix.csv", csv);
  }

  function onThresholdsOpen(open) {
    setThresholdsOpen(open);
    if (!open) setBandThresholds(null);
  }

  async function onCompute() {
    setBusy(true);
    setError("");
    setPendingSample(false);
    try {
      const next = await computeMatrix();
      setState(next);
      setSelected(null);
      setExpandedScores([]);
      setOnline(true);
    } catch (caught) {
      if (caught?.name === "TypeError") setOnline(false);
      setError(failureMessage(caught, "Could not compute the matrix."));
    } finally {
      setBusy(false);
    }
  }

  async function applySample() {
    setBusy(true);
    setError("");
    setPendingSample(false);
    try {
      const next = await loadSample();
      setState(next);
      setSelected(null);
      setOnline(true);
    } catch (caught) {
      if (caught?.name === "TypeError") setOnline(false);
      setError(failureMessage(caught, "Could not load the sample scale."));
    } finally {
      setBusy(false);
    }
  }

  function onSampleClick() {
    if (state.levels.length === 0) {
      applySample();
      return;
    }
    setPendingSample(true);
  }

  async function onSaveMatrix() {
    const name = matrixName.trim();
    if (!name) {
      setError("Name is required.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const saved = await saveMatrix(name);
      const rows = await fetchMatrices();
      setSavedMatrices(rows);
      setLoadedMatrixId(saved.id);
      setMatrixName(saved.name);
      setOnline(true);
    } catch (caught) {
      if (caught?.name === "TypeError") setOnline(false);
      setError(failureMessage(caught, "Could not save that risk matrix."));
    } finally {
      setBusy(false);
    }
  }

  async function onLoadMatrix(event) {
    const matrixId = event.target.value;
    setLoadedMatrixId(matrixId);
    if (!matrixId) return;
    setBusy(true);
    setError("");
    setPendingSample(false);
    try {
      const next = await loadSavedMatrix(matrixId);
      setState(next);
      setSelected(null);
      setExpandedScores([]);
      const chosen = savedMatrices.find((item) => item.id === matrixId);
      if (chosen) setMatrixName(chosen.name);
      setOnline(true);
    } catch (caught) {
      if (caught?.name === "TypeError") setOnline(false);
      setError(failureMessage(caught, "Could not load that risk matrix."));
    } finally {
      setBusy(false);
    }
  }

  const missing = missingDimensions(state.levels);

  useEffect(() => {
    if (!selected) {
      setRecordDetail(null);
      setRecordError("");
      setRecordLoading(false);
      return undefined;
    }
    let active = true;
    setRecordLoading(true);
    setRecordError("");
    setRecordDetail(null);
    const request =
      selected.type === "risk"
        ? fetchRiskDetail(selected.id)
        : fetchScoreGroup(selected.score, selected.detectabilityId);
    request
      .then((detail) => {
        if (!active) return;
        setRecordDetail(detail);
      })
      .catch((caught) => {
        if (!active) return;
        setRecordDetail(null);
        setRecordError(failureMessage(caught, "Could not load that record."));
      })
      .finally(() => {
        if (active) setRecordLoading(false);
      });
    return () => {
      active = false;
    };
  }, [selected]);

  return (
    <main className="page">
      <header className="masthead">
        <PageNav current="matrix" />
        <p className={online ? "status" : "status is-offline"}>
          <span className="dot" aria-hidden="true" />
          {online ? "Risk matrix service connected" : "Risk matrix service offline"}
        </p>
        <h1>Risk Matrices</h1>
        <p className="lede">
          Set severity, occurrence, and detectability, then compute every combination. Risk is severity ×
          occurrence × detectability. Criticality collapses severity and occurrence.
        </p>
      </header>

      <section className="dimensions" aria-label="Risk dimensions">
        {DIMENSIONS.map((dimension) => {
          const columnLevels = levelsOf(state.levels, dimension.kind);
          return (
            <DimensionColumn
              key={`${dimension.kind}:${columnLevels.map((level) => level.id).join("|")}`}
              dimension={dimension}
              levels={columnLevels}
              disabled={busy}
              onCreate={(value) => saveLevel(() => createLevel({ kind: dimension.kind, ...value }))}
              onUpdate={(id, value) => saveLevel(() => updateLevel(id, value))}
              onDelete={onDelete}
            />
          );
        })}
      </section>

      {error ? (
        <p className="banner" role="alert">
          {error}
        </p>
      ) : null}

      <div className="actions">
        {pendingSample ? (
          <div className="confirm" role="group" aria-label="Replace levels with the sample scale">
            <p>Replace the current levels with the sample scale? Computed records will be cleared.</p>
            <button type="button" className="button primary" onClick={applySample} disabled={busy}>
              Replace
            </button>
            <button type="button" className="button" onClick={() => setPendingSample(false)} disabled={busy}>
              Cancel
            </button>
          </div>
        ) : (
          <>
            <button type="button" className="button primary" onClick={onCompute} disabled={busy}>
              Compute matrix
            </button>
            <button type="button" className="button" onClick={onSampleClick} disabled={busy}>
              Load sample scale
            </button>
            <p className="actions-note">
              {missing.length > 0
                ? `Add a level for ${missing.join(", ")} before computing.`
                : "Compute creates one criticality record for every severity and occurrence, and one risk record for every severity, occurrence, and detectability."}
            </p>
          </>
        )}
      </div>

      <section className="stage" aria-label="Risk Matrix">
        <div className="stage-head">
          <div>
            <h2>Risk Matrix</h2>
            <p className="stage-note">
              {state.risks.length === 0
                ? "Nothing computed yet."
                : `${state.criticalities.length} criticality records · ${state.risks.length} risk records`}
            </p>
          </div>
          <div className="stage-tools">
            <button type="button" className="button" onClick={onExport} disabled={busy || state.risks.length === 0}>
              Export CSV
            </button>
            <div className="views" role="group" aria-label="Criticality rows">
              <button type="button" onClick={() => setExpandedScores(criticalityScores(state.criticalities))} disabled={state.risks.length === 0}>
                Expand all
              </button>
              <button type="button" onClick={() => setExpandedScores([])} disabled={expandedScores.length === 0}>
                Collapse all
              </button>
            </div>
          </div>
        </div>

        <form
          className="matrix-library"
          onSubmit={(event) => {
            event.preventDefault();
            onSaveMatrix();
          }}
        >
          <div className="field">
            <label htmlFor="matrix-name">Name</label>
            <input
              id="matrix-name"
              value={matrixName}
              maxLength={MATRIX_NAME_MAX}
              onChange={(event) => setMatrixName(event.target.value)}
              disabled={busy}
            />
          </div>
          <button type="submit" className="button primary" disabled={busy || state.risks.length === 0}>
            Save
          </button>
          <div className="field">
            <label htmlFor="saved-matrices">Saved</label>
            <select
              id="saved-matrices"
              value={loadedMatrixId}
              onChange={onLoadMatrix}
              disabled={busy || savedMatrices.length === 0}
            >
              <option value="">Select a matrix</option>
              {savedMatrices.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </div>
        </form>

        <div className="stage-layout">
          <div className="matrix-panel">
            {state.risks.length === 0 ? (
              <p className="empty">Add a level for each dimension, then compute every combination.</p>
            ) : (
              <RiskTable
                levels={state.levels}
                criticalities={state.criticalities}
                risks={state.risks}
                expandedScores={expandedScores}
                selected={selected}
                onToggleScore={(score) =>
                  setExpandedScores((current) =>
                    current.includes(score) ? current.filter((item) => item !== score) : [...current, score],
                  )
                }
                thresholds={bandThresholds}
                thresholdsOpen={thresholdsOpen}
                onThresholdsOpen={onThresholdsOpen}
                onSelect={setSelected}
              />
            )}
          </div>
          <aside className="detail" aria-label="Selected record">
            <h2>Record</h2>
            {recordLoading ? <p className="empty">Loading record…</p> : null}
            {!recordLoading && recordError ? <p className="empty">{recordError}</p> : null}
            {!recordLoading && !recordError && selected?.type === "risk" && recordDetail?.severity ? (
              <RiskDetail detail={recordDetail} thresholds={bandThresholds} maxScore={riskMax} />
            ) : null}
            {!recordLoading && !recordError && selected?.type === "score" && Array.isArray(recordDetail?.records) ? (
              <ScoreDetail detail={recordDetail} thresholds={bandThresholds} maxScore={riskMax} />
            ) : null}
            {!selected && !recordLoading ? (
              <p className="empty">
                Select a cell to see the severity, occurrence, and detectability records behind that score.
              </p>
            ) : null}
          </aside>
        </div>
      </section>

      {thresholdsOpen && state.risks.length > 0 ? (
        <ThresholdFrame maxScore={riskMax} thresholds={bandThresholds} onSave={setBandThresholds} />
      ) : null}
    </main>
  );
}

function DimensionColumn({ dimension, levels, disabled, onCreate, onUpdate, onDelete }) {
  const [draft, setDraft] = useState(() => blankDraft(levels));
  const [editingId, setEditingId] = useState(null);
  const [errors, setErrors] = useState({});

  function change(field, value) {
    setDraft((current) => ({ ...current, [field]: value }));
    setErrors((current) => {
      if (!current[field] && !current.form) return current;
      const next = { ...current };
      delete next[field];
      delete next.form;
      return next;
    });
  }

  function startEdit(level) {
    setEditingId(level.id);
    setDraft({
      rank: String(level.rank),
      name: level.name,
      description: level.description ?? "",
    });
    setErrors({});
  }

  function cancelEdit() {
    setEditingId(null);
    setDraft(blankDraft(levels));
    setErrors({});
  }

  async function onSubmit(event) {
    event.preventDefault();
    const siblings = levels.filter((level) => level.id !== editingId);
    const result = validateLevel(draft, siblings);
    setErrors(result.errors);
    if (!result.ok) return;
    try {
      if (editingId === null) await onCreate(result.value);
      else await onUpdate(editingId, result.value);
      const nextLevels =
        editingId === null
          ? [...levels, { id: -1, rank: result.value.rank }]
          : levels.map((level) => (level.id === editingId ? { ...level, rank: result.value.rank } : level));
      setEditingId(null);
      setDraft(blankDraft(nextLevels));
      setErrors({});
    } catch (caught) {
      setErrors({ form: caught.message });
    }
  }

  const rankId = `${dimension.kind}-rank`;
  const nameId = `${dimension.kind}-name`;
  const descriptionId = `${dimension.kind}-description`;

  return (
    <section className="panel" aria-labelledby={`${dimension.kind}-title`}>
      <div className="panel-layout">
        <div className="panel-intro">
          <div className="card-head">
            <h2 id={`${dimension.kind}-title`}>{dimension.title}</h2>
            <span className="count">{levels.length}</span>
          </div>
          <p className="blurb">{dimension.blurb}</p>
        </div>
        <div className="panel-body">
          <form className="level-form" onSubmit={onSubmit}>
            <div className="field rank-field">
              <label htmlFor={rankId}>Rank</label>
              <input
                id={rankId}
                value={draft.rank}
                onChange={(event) => change("rank", event.target.value)}
                inputMode="numeric"
                aria-invalid={errors.rank ? "true" : "false"}
                disabled={disabled}
              />
              {errors.rank ? <p className="form-error">{errors.rank}</p> : null}
            </div>
            <div className="field name-field">
              <label htmlFor={nameId}>Name</label>
              <input
                id={nameId}
                value={draft.name}
                onChange={(event) => change("name", event.target.value)}
                maxLength={NAME_MAX}
                aria-invalid={errors.name ? "true" : "false"}
                disabled={disabled}
              />
              {errors.name ? <p className="form-error">{errors.name}</p> : null}
            </div>
            <div className="field description-field">
              <label htmlFor={descriptionId}>Description</label>
              <input
                id={descriptionId}
                value={draft.description}
                onChange={(event) => change("description", event.target.value)}
                maxLength={DESCRIPTION_MAX}
                aria-invalid={errors.description ? "true" : "false"}
                disabled={disabled}
              />
              {errors.description ? <p className="form-error">{errors.description}</p> : null}
            </div>
            <div className="form-actions">
              <button
                type="submit"
                className="button primary"
                disabled={disabled}
                aria-label={`${editingId === null ? "Add" : "Save"} ${dimension.title.toLowerCase()} level`}
              >
                {editingId === null ? "Add level" : "Save level"}
              </button>
              {editingId !== null ? (
                <button type="button" className="text-button" onClick={cancelEdit} disabled={disabled}>
                  Cancel
                </button>
              ) : null}
            </div>
            {errors.form ? <p className="form-error">{errors.form}</p> : null}
          </form>
          {levels.length === 0 ? (
            <p className="empty">No {dimension.title.toLowerCase()} levels yet.</p>
          ) : (
            <ul className="level-list">
              {levels.map((level) => (
                <li key={level.id} className={level.id === editingId ? "level is-editing" : "level"}>
                  <div className="level-main">
                    <span className="rank-badge">{level.rank}</span>
                    <div>
                      <strong>{level.name}</strong>
                      {level.description ? <p>{level.description}</p> : null}
                    </div>
                  </div>
                  <div className="level-actions">
                    <button
                      type="button"
                      className="text-button"
                      aria-label={`Edit ${dimension.title.toLowerCase()} ${level.rank} ${level.name}`}
                      onClick={() => startEdit(level)}
                      disabled={disabled}
                    >
                      Edit
                    </button>
                    <button
                      type="button"
                      className="text-button"
                      aria-label={`Delete ${dimension.title.toLowerCase()} ${level.rank} ${level.name}`}
                      onClick={() => onDelete(level.id)}
                      disabled={disabled}
                    >
                      Delete
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </section>
  );
}

function downloadCsv(filename, csv) {
  const blob = new Blob([`\uFEFF${csv}`], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

function Legend({ maxScore, thresholds, open, onOpenChange }) {
  return (
    <div className="legend-row">
      <div className="legend-main">
        <ul className="legend" aria-label="Score colors">
          {RISK_BANDS.map((label, index) => (
            <li key={label}>
              <span className={`swatch heat-${index}`} aria-hidden="true" />
              {label}
            </li>
          ))}
        </ul>
        <label className="threshold-toggle">
          <input
            type="checkbox"
            checked={open}
            onChange={(event) => onOpenChange(event.target.checked)}
            aria-controls="band-thresholds"
            aria-expanded={open}
          />
          Set thresholds
        </label>
      </div>
      <p className="legend-note">
        {thresholds
          ? `Colors use the saved thresholds. Scores run from 0 to ${maxScore}.`
          : `Colors compare each score with the highest product on this scale, ${maxScore}.`}
      </p>
    </div>
  );
}

function ThresholdFrame({ maxScore, thresholds, onSave }) {
  const [draft, setDraft] = useState(() => (thresholds ?? defaultBandThresholds(maxScore)).map(String));
  const [fieldErrors, setFieldErrors] = useState({});

  useEffect(() => {
    setDraft((thresholds ?? defaultBandThresholds(maxScore)).map(String));
    setFieldErrors({});
  }, [thresholds, maxScore]);

  function changeThreshold(index, raw) {
    const digits = raw.replace(/\D/g, "");
    if (digits !== "" && Number(digits) > maxScore) return;
    setDraft((current) => current.map((value, item) => (item === index ? digits : value)));
    setFieldErrors((current) => {
      if (!current[index]) return current;
      const next = { ...current };
      delete next[index];
      return next;
    });
  }

  function onSubmit(event) {
    event.preventDefault();
    const result = validateBandThresholds(draft, maxScore);
    setFieldErrors(result.fieldErrors);
    if (!result.ok) return;
    onSave(result.values);
  }

  return (
    <section className="threshold-frame" aria-labelledby="band-thresholds-title">
      <h2 id="band-thresholds-title">Band thresholds</h2>
      <form id="band-thresholds" className="threshold-panel" onSubmit={onSubmit}>
        <p>Highest score still included in each band. A higher band cannot use a lower threshold.</p>
        <div className="threshold-fields">
          {RISK_BANDS.map((label, index) => (
            <div key={label} className="threshold-field">
              <label htmlFor={`band-threshold-${index}`}>
                <span className={`swatch heat-${index}`} aria-hidden="true" />
                {label}
              </label>
              <input
                id={`band-threshold-${index}`}
                value={draft[index] ?? ""}
                onChange={(event) => changeThreshold(index, event.target.value)}
                inputMode="numeric"
                aria-invalid={fieldErrors[index] ? "true" : "false"}
              />
              {fieldErrors[index] ? <p className="form-error">{fieldErrors[index]}</p> : null}
            </div>
          ))}
        </div>
        <div className="form-actions">
          <button type="submit" className="button primary">
            Save thresholds
          </button>
        </div>
      </form>
    </section>
  );
}

function ScoreToggle({ score, expanded, count, onToggle }) {
  return (
    <button
      type="button"
      className="group-toggle"
      aria-expanded={expanded}
      aria-label={`${expanded ? "Collapse" : "Expand"} criticality ${score}, ${count} ${count === 1 ? "combination" : "combinations"}`}
      onClick={() => onToggle(score)}
    >
      <span className="chevron" aria-hidden="true">
        {expanded ? "▾" : "▸"}
      </span>
      <span className="axis-name">Criticality {score}</span>
    </button>
  );
}

function RiskCell({ score, maxScore, thresholds, selected, label, onSelect }) {
  return (
    <button
      type="button"
      className={`cell heat-${heatBand(score, maxScore, thresholds)} ${selected ? "is-selected" : ""}`}
      aria-label={label}
      aria-pressed={selected}
      title={label}
      data-score={score ?? ""}
      disabled={score === null}
      onClick={onSelect}
    >
      {score ?? "–"}
    </button>
  );
}

function RiskTable({
  levels,
  criticalities,
  risks,
  expandedScores,
  selected,
  thresholds,
  thresholdsOpen,
  onThresholdsOpen,
  onToggleScore,
  onSelect,
}) {
  const grid = buildRiskGroups(levels, criticalities, risks);
  return (
    <>
      <div className="matrix-scroll" tabIndex={0} aria-label="Risk Matrix">
        <table className="matrix is-risk">
          <caption>
            Rows are criticality scores. Expand a score to see each severity and occurrence. Columns are
            detectability.
          </caption>
          <thead>
            <tr>
              <th scope="col">Criticality \ Detectability</th>
              {grid.detectabilities.map((detectability) => (
                <th key={detectability.id} scope="col">
                  <span className="axis-rank">{detectability.rank}</span>
                  <span className="axis-name">{detectability.name}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {grid.groups.map((group) => {
              const expanded = expandedScores.includes(group.score);
              return (
                <Fragment key={group.score}>
                  {expanded ? (
                    <tr className="group-row">
                      <th scope="rowgroup">
                        <ScoreToggle
                          score={group.score}
                          expanded
                          count={group.combinations.length}
                          onToggle={onToggleScore}
                        />
                        <span className="axis-meta">
                          {group.combinations.length}{" "}
                          {group.combinations.length === 1 ? "combination" : "combinations"}
                        </span>
                      </th>
                      <td className="group-span" colSpan={grid.detectabilities.length}>
                        {group.combinations.length} severity × occurrence{" "}
                        {group.combinations.length === 1 ? "combination" : "combinations"}
                      </td>
                    </tr>
                  ) : (
                    <tr>
                      <th scope="row">
                        <ScoreToggle
                          score={group.score}
                          expanded={false}
                          count={group.combinations.length}
                          onToggle={onToggleScore}
                        />
                        <span className="axis-meta">
                          {group.combinations.length === 1
                            ? `${levelName(group.combinations[0].severity)} × ${levelName(group.combinations[0].occurrence)}`
                            : `${group.combinations.length} combinations`}
                        </span>
                      </th>
                      {group.cells.map((cell) => {
                        const single = cell.records.length === 1 ? cell.records[0] : null;
                        const label = `Risk ${cell.score ?? "not computed"}. Criticality ${group.score} and ${cell.detectability.name} detectability, ${group.combinations.length} ${group.combinations.length === 1 ? "combination" : "combinations"}.`;
                        const isSelected = single
                          ? selected?.type === "risk" && selected.id === single.id
                          : selected?.type === "score" &&
                            selected.score === group.score &&
                            selected.detectabilityId === cell.detectability.id;
                        return (
                          <td key={cell.detectability.id}>
                            <RiskCell
                              score={cell.score}
                              maxScore={grid.maxScore}
                              thresholds={thresholds}
                              selected={isSelected}
                              label={label}
                              onSelect={() =>
                                onSelect(
                                  single
                                    ? { type: "risk", id: single.id }
                                    : { type: "score", score: group.score, detectabilityId: cell.detectability.id },
                                )
                              }
                            />
                          </td>
                        );
                      })}
                    </tr>
                  )}
                  {expanded
                    ? group.combinations.map((row) => (
                        <tr key={row.criticality.id}>
                          <th scope="row" className="combination-label">
                            <span className="axis-name">
                              {levelName(row.severity)} × {levelName(row.occurrence)}
                            </span>
                            <span className="axis-meta">Criticality record {row.criticality.id}</span>
                          </th>
                          {row.cells.map((cell) => {
                            const label = `Risk ${cell.score ?? "not computed"}. Criticality ${group.score}, ${row.severity?.name ?? "missing"} severity and ${row.occurrence?.name ?? "missing"} occurrence, ${cell.detectability.name} detectability.`;
                            return (
                              <td key={cell.detectability.id}>
                                <RiskCell
                                  score={cell.score}
                                  maxScore={grid.maxScore}
                                  thresholds={thresholds}
                                  selected={selected?.type === "risk" && selected.id === cell.record?.id}
                                  label={label}
                                  onSelect={() => onSelect({ type: "risk", id: cell.record.id })}
                                />
                              </td>
                            );
                          })}
                        </tr>
                      ))
                    : null}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
      <Legend
        maxScore={grid.maxScore}
        thresholds={thresholds}
        open={thresholdsOpen}
        onOpenChange={onThresholdsOpen}
      />
    </>
  );
}

function ScoreReadout({ score, maxScore, thresholds, label }) {
  return (
    <p className="score-readout">
      <span className={`swatch heat-${heatBand(score, maxScore, thresholds)}`} aria-hidden="true" />
      <span className="score-number">{score}</span>
      <span className="score-label">{label}</span>
    </p>
  );
}

function RiskDetail({ detail, thresholds, maxScore }) {
  const { severity, occurrence, detectability } = detail;
  return (
    <>
      <p className="kicker">Risk record {detail.id}</p>
      <ScoreReadout score={detail.score} maxScore={maxScore} thresholds={thresholds} label="Risk score" />
      <p className="formula">
        {severity.rank} × {occurrence.rank} × {detectability.rank} = {detail.score}
      </p>
      <dl>
        <div>
          <dt>Severity</dt>
          <dd>
            Record {severity.id} · {levelName(severity)}
          </dd>
        </div>
        <div>
          <dt>Occurrence</dt>
          <dd>
            Record {occurrence.id} · {levelName(occurrence)}
          </dd>
        </div>
        <div>
          <dt>Detectability</dt>
          <dd>
            Record {detectability.id} · {levelName(detectability)}
          </dd>
        </div>
        <div>
          <dt>Criticality</dt>
          <dd>
            Record {detail.criticality_id} · score {detail.criticality_score}
          </dd>
        </div>
      </dl>
    </>
  );
}

function ScoreDetail({ detail, thresholds, maxScore }) {
  return (
    <>
      <p className="kicker">Criticality {detail.criticality_score}</p>
      {detail.risk_score !== null ? (
        <ScoreReadout score={detail.risk_score} maxScore={maxScore} thresholds={thresholds} label="Risk score" />
      ) : null}
      <p className="formula">
        {detail.criticality_score} × {detail.detectability.rank} = {detail.risk_score ?? "–"}
      </p>
      <dl>
        <div>
          <dt>Detectability</dt>
          <dd>
            Record {detail.detectability.id} · {levelName(detail.detectability)}
          </dd>
        </div>
      </dl>
      <ul className="combination-list">
        {detail.records.map((record) => (
          <li key={record.risk_id}>
            <strong>
              {levelName(record.severity)} × {levelName(record.occurrence)}
            </strong>
            <span>
              Risk record {record.risk_id} · criticality record {record.criticality_id}
            </span>
          </li>
        ))}
      </ul>
    </>
  );
}

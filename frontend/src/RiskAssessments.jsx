import { useEffect, useRef, useState } from "react";
import {
  createAssessment,
  deleteAssessment,
  fetchAssessments,
  fetchMatrices,
  updateAssessment,
} from "./api.js";
import PageNav from "./PageNav.jsx";

const DESCRIPTION_MAX = 2000;

function failureMessage(error, fallback) {
  if (error?.name === "TypeError") return "Cannot reach the risk matrix service.";
  return error?.message || fallback;
}

function assessmentCount(count) {
  if (count === 1) return "1 risk assessment";
  return `${count} risk assessments`;
}

function ActionsMenu({ row, open, disabled, onToggle, onClose, onDelete }) {
  const rootRef = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    function onPointerDown(event) {
      if (!rootRef.current?.contains(event.target)) onClose();
    }
    function onKeyDown(event) {
      if (event.key === "Escape") onClose();
    }
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open, onClose]);

  return (
    <div className="row-actions" ref={rootRef}>
      <button
        type="button"
        className="button actions-trigger"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={`Actions for ${row.id}`}
        disabled={disabled}
        onClick={onToggle}
      >
        Actions
      </button>
      {open ? (
        <div className="actions-menu" role="menu" aria-label={`Actions for ${row.id}`}>
          <button type="button" className="actions-item" role="menuitem" onClick={onDelete}>
            Delete
          </button>
        </div>
      ) : null}
    </div>
  );
}

export default function RiskAssessments() {
  const [rows, setRows] = useState([]);
  const [matrices, setMatrices] = useState([]);
  const [drafts, setDrafts] = useState({});
  const [savingMatrixId, setSavingMatrixId] = useState(null);
  const [online, setOnline] = useState(false);
  const [checked, setChecked] = useState(false);
  const [creating, setCreating] = useState(false);
  const [deletingId, setDeletingId] = useState(null);
  const [openMenuId, setOpenMenuId] = useState(null);
  const [error, setError] = useState("");
  const [focusId, setFocusId] = useState(null);
  const focusRef = useRef(null);

  useEffect(() => {
    document.title = "Risk Assessments";
  }, []);

  useEffect(() => {
    let active = true;
    Promise.all([fetchAssessments(), fetchMatrices()])
      .then(([next, saved]) => {
        if (!active) return;
        setRows(next);
        setMatrices(saved);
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
    focusRef.current?.focus();
  }, [focusId]);

  async function onCreate() {
    setCreating(true);
    setError("");
    try {
      const created = await createAssessment({});
      const next = await fetchAssessments();
      setRows(next);
      setOnline(true);
      setFocusId(created.id);
    } catch (caught) {
      setOnline(false);
      setError(failureMessage(caught, "Could not create that risk assessment."));
    } finally {
      setCreating(false);
    }
  }

  async function onMatrixChange(row, value) {
    const riskMatrixId = value || null;
    if ((row.risk_matrix_id ?? null) === riskMatrixId) return;
    setSavingMatrixId(row.id);
    setError("");
    setRows((current) =>
      current.map((item) => (item.id === row.id ? { ...item, risk_matrix_id: riskMatrixId } : item)),
    );
    try {
      const saved = await updateAssessment(row.id, { risk_matrix_id: riskMatrixId });
      setRows((current) => current.map((item) => (item.id === saved.id ? saved : item)));
      setOnline(true);
    } catch (caught) {
      setRows((current) => current.map((item) => (item.id === row.id ? row : item)));
      const message = failureMessage(caught, "Could not save that risk matrix.");
      if (caught?.name === "TypeError" || message.includes("PostgreSQL")) setOnline(false);
      setError(message);
    } finally {
      setSavingMatrixId(null);
    }
  }

  async function onDelete(row) {
    setOpenMenuId(null);
    setDeletingId(row.id);
    setError("");
    try {
      await deleteAssessment(row.id);
      setRows((current) => current.filter((item) => item.id !== row.id));
      setDrafts((current) => {
        if (!(row.id in current)) return current;
        const copy = { ...current };
        delete copy[row.id];
        return copy;
      });
      setOnline(true);
    } catch (caught) {
      const message = failureMessage(caught, "Could not delete that risk assessment.");
      if (caught?.name === "TypeError" || message.includes("PostgreSQL")) setOnline(false);
      setError(message);
    } finally {
      setDeletingId(null);
    }
  }

  function onDescriptionChange(id, value) {
    setDrafts((current) => ({ ...current, [id]: value }));
  }

  async function onDescriptionBlur(row, value) {
    const next = value.trim();
    if (next === row.description) {
      setDrafts((current) => {
        if (!(row.id in current)) return current;
        const copy = { ...current };
        delete copy[row.id];
        return copy;
      });
      return;
    }
    setError("");
    try {
      const saved = await updateAssessment(row.id, { description: next });
      setRows((current) => current.map((item) => (item.id === saved.id ? saved : item)));
      setDrafts((current) => {
        if (!(row.id in current)) return current;
        const copy = { ...current };
        delete copy[row.id];
        return copy;
      });
      setOnline(true);
    } catch (caught) {
      const message = failureMessage(caught, "Could not save that description.");
      if (caught?.name === "TypeError" || message.includes("PostgreSQL")) setOnline(false);
      setError(message);
    }
  }

  return (
    <main className="page">
      <header className="masthead">
        <PageNav current="assessments" />
        <p className={checked ? (online ? "status" : "status is-offline") : "status is-pending"}>
          <span className="dot" aria-hidden="true" />
          {!checked ? "Checking PostgreSQL…" : online ? "PostgreSQL connected" : "PostgreSQL offline"}
        </p>
        <h1>Risk Assessments</h1>
        <p className="lede">
          Create a risk assessment for each situation you want to score. Assessments are stored in PostgreSQL.
          Choose a saved matrix in the Risk Matrix column.
        </p>
      </header>

      {error ? (
        <p className="banner" role="alert">
          {error}
        </p>
      ) : null}

      <section className="stage builder-stage" aria-label="Risk Assessments">
        <div className="stage-head">
          <div>
            <h2>Risk Assessments</h2>
            <p className="stage-note">{assessmentCount(rows.length)}</p>
          </div>
          <button
            type="button"
            className="plus-button"
            aria-label="Create risk assessment"
            onClick={onCreate}
            disabled={creating}
          >
            +
          </button>
        </div>

        <div className="builder-scroll assessments-scroll">
          <table className="builder-table">
            <thead>
              <tr>
                <th scope="col">ID</th>
                <th scope="col">Description</th>
                <th scope="col">Risk Matrix</th>
                <th scope="col">Actions</th>
              </tr>
            </thead>
            <tbody>
              {rows.length === 0 ? (
                <tr>
                  <td className="builder-empty" colSpan={4}>
                    No risk assessments yet.
                  </td>
                </tr>
              ) : (
                rows.map((row) => (
                  <tr key={row.id}>
                    <td className="builder-id">{row.id}</td>
                    <td>
                      <input
                        ref={row.id === focusId ? focusRef : undefined}
                        aria-label={`Description for ${row.id}`}
                        value={drafts[row.id] ?? row.description}
                        maxLength={DESCRIPTION_MAX}
                        onChange={(event) => onDescriptionChange(row.id, event.target.value)}
                        onBlur={(event) => onDescriptionBlur(row, event.currentTarget.value)}
                        onKeyDown={(event) => {
                          if (event.key === "Enter") event.currentTarget.blur();
                        }}
                      />
                    </td>
                    <td className="builder-matrix">
                      <select
                        aria-label={`Risk Matrix for ${row.id}`}
                        value={row.risk_matrix_id ?? ""}
                        onChange={(event) => onMatrixChange(row, event.target.value)}
                        disabled={savingMatrixId === row.id}
                      >
                        <option value="">Not linked</option>
                        {matrices.map((matrix) => (
                          <option key={matrix.id} value={matrix.id}>
                            {matrix.name}
                          </option>
                        ))}
                        {row.risk_matrix_id && !matrices.some((matrix) => matrix.id === row.risk_matrix_id) ? (
                          <option value={row.risk_matrix_id}>{row.risk_matrix_id}</option>
                        ) : null}
                      </select>
                    </td>
                    <td className="builder-actions">
                      <ActionsMenu
                        row={row}
                        open={openMenuId === row.id}
                        disabled={deletingId === row.id}
                        onToggle={() => setOpenMenuId((current) => (current === row.id ? null : row.id))}
                        onClose={() => setOpenMenuId((current) => (current === row.id ? null : current))}
                        onDelete={() => onDelete(row)}
                      />
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>
    </main>
  );
}

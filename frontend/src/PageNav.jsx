const PAGES = [
  { id: "matrix", href: "/", label: "Risk Matrices" },
  { id: "assessments", href: "/assessments", label: "Risk Assessments" },
  { id: "builder", href: "/builder", label: "Risk Builder" },
];

const AGENT_PORT = 5176;

export default function PageNav({ current }) {
  const agentHref = `${window.location.protocol}//${window.location.hostname}:${AGENT_PORT}/`;
  const pages = [...PAGES, { id: "agent", href: agentHref, label: "Agent" }];
  return (
    <nav className="page-nav" aria-label="Pages">
      {pages.map((page) => (
        <a
          key={page.id}
          href={page.href}
          className={page.id === current ? "is-active" : undefined}
          aria-current={page.id === current ? "page" : undefined}
        >
          {page.label}
        </a>
      ))}
    </nav>
  );
}

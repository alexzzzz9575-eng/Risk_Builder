const PAGES = [
  { id: "matrix", href: "/", label: "Risk Matrices" },
  { id: "assessments", href: "/assessments", label: "Risk Assessments" },
  { id: "builder", href: "/builder", label: "Risk Builder" },
];

export default function PageNav({ current }) {
  return (
    <nav className="page-nav" aria-label="Pages">
      {PAGES.map((page) => (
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

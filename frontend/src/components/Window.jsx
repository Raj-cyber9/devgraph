// A pixel-bordered window with a title bar, in the spirit of NES.css / 98.css.
export default function Window({ title, note, className = "", children }) {
  return (
    <section className={`win px-box ${className}`}>
      <header className="win-bar">
        <span className="win-dots" aria-hidden="true">
          <i />
          <i />
          <i />
        </span>
        <h2 className="win-title">{title}</h2>
        {note && <span className="win-note">{note}</span>}
      </header>
      <div className="win-body">{children}</div>
    </section>
  );
}

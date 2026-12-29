export function SiteClosedPage() {
  return (
    <div className="site-closed">
      <div className="site-closed-glow site-closed-glow--one" aria-hidden="true" />
      <div className="site-closed-glow site-closed-glow--two" aria-hidden="true" />
      <main className="site-closed-card">
        <div className="site-closed-top">
          <img className="site-closed-logo" src="/glosix-logo.svg" alt="" width={40} height={40} />
          <div>
            <div className="site-closed-brand">Glosix</div>
            <div className="site-closed-status">
              <span className="site-closed-pulse" aria-hidden="true" />
              Сервис на паузе
            </div>
          </div>
        </div>

        <p className="site-closed-mark" aria-hidden="true">“</p>
        <blockquote className="site-closed-quote">
          Даже ассистенту иногда нужно подумать в тишине.
        </blockquote>

        <h1>Сайт временно закрыт</h1>
        <p className="site-closed-lead">
          Мы обновляем поиск, чат и генерацию. Можно не обновлять страницу:
          она сама откроется, когда работы закончатся.
        </p>

        <div className="site-closed-meta">
          <span>История сохранится</span>
          <span>Подписка на месте</span>
          <span>Ничего делать не нужно</span>
        </div>
      </main>
    </div>
  );
}

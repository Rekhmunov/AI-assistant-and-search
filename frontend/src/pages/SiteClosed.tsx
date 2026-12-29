export function SiteClosedPage() {
  return (
    <div className="site-closed">
      <main className="site-closed-card">
        <div className="site-closed-brand">
          <span className="site-closed-dot" aria-hidden="true" />
          Glosix
        </div>
        <p className="site-closed-kicker">Сервис на паузе</p>
        <h1>Сайт временно закрыт</h1>
        <blockquote className="site-closed-quote">
          Даже ассистенту иногда нужно подумать в тишине.
        </blockquote>
        <p className="site-closed-lead">
          Мы обновляем Glosix и скоро снова откроем поиск, чат и генерацию.
          Возвращаться никуда не нужно: эта страница сама сменится, когда работы закончатся.
        </p>
        <ul className="site-closed-points">
          <li>История диалогов и подписка сохраняются</li>
          <li>Ничего дополнительно делать не нужно</li>
          <li>Страница проверяет статус сама, без перезагрузки</li>
        </ul>
      </main>
    </div>
  );
}

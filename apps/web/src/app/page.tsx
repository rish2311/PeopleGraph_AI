'use client';
import ChatPanel from '../components/ChatPanel';
import PeopleSearch from '../components/PeopleSearch';

export default function Home() {
  return (
    <main className="page workspace-page">
      <header>
        <div className="header-left">
          <span className="wordmark">
            <span className="symbol">✦</span> PeopleGraph <span className="accent">AI</span>
          </span>
        </div>
        <span className="tag">Directory and chat</span>
      </header>
      <div className="split">
        <PeopleSearch />
        <ChatPanel />
      </div>
    </main>
  );
}

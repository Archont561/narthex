import Link from 'next/link';
import {
  ArrowDownRight,
  ArrowRight,
  ArrowUpRight,
  Bot,
  Braces,
  Terminal,
} from 'lucide-react';
import { NarthexMark } from '@/components/brand';

const features = [
  {
    number: '01',
    icon: Braces,
    title: 'Declare it in Python',
    body: 'A typed function carries its command name, help, inputs, and return value. Keep the app as the source of truth.',
  },
  {
    number: '02',
    icon: Terminal,
    title: 'Give the terminal a contract',
    body: 'Generate a predictable command line with consistent help, output, JSON records, and shell workflows.',
  },
  {
    number: '03',
    icon: Bot,
    title: 'Offer tools by choice',
    body: 'Expose selected commands to agents over MCP. The handler stays the same; the transport is opt-in.',
  },
];

export default function Home() {
  return (
    <main className="home">
      <div className="home-shell">
        <header className="home-nav">
          <Link className="brand-link" href="/" aria-label="Narthex home">
            <NarthexMark />
            <span>narthex</span>
          </Link>
          <nav aria-label="Main navigation">
            <Link className="nav-link" href="/docs">Documentation</Link>
            <Link className="nav-link" href="/docs/reference/python-api/narthex">API</Link>
            <Link
              className="nav-button"
              href="/docs/tutorials/ten-minute-cli"
            >
              Get started <ArrowRight size={15} />
            </Link>
          </nav>
        </header>

        <section className="hero">
          <div className="hero-copy">
            <div className="eyebrow"><span className="status-dot" /> A COMMAND LINE, NOT A SECOND API</div>
            <h1>One declaration.<br />Every <em>surface.</em></h1>
            <p className="hero-desc">
              Build typed command-line tools where help, inputs, output, and
              agent tools all come from one app, in Python or Rust.
            </p>
            <div className="hero-actions">
              <Link className="primary-button" href="/docs/tutorials/ten-minute-cli">
                Build your first CLI <ArrowRight size={17} />
              </Link>
              <Link className="secondary-button" href="/docs">
                Explore the docs <ArrowDownRight size={17} />
              </Link>
            </div>
            <p className="hero-note"><span>✳</span> Rust-backed · Prototype · MIT</p>
          </div>

          <div className="hero-visual" aria-label="Narthex checks a Python CLI app">
            <div className="arch-shape" />
            <div className="terminal-card">
              <div className="terminal-top">
                <div className="terminal-dots"><i /><i /><i /></div>
                <span>THE APP, CHECKED</span>
                <Terminal size={15} />
              </div>
              <div className="terminal-body">
                <div className="terminal-path">~/todobox <span>✳</span></div>
                <div className="terminal-command"><span>$</span> narthex check --target todobox.cli:app</div>
                <div className="terminal-rule" />
                <div className="terminal-result-label">declarations are consistent</div>
                <div className="terminal-result">todobox: ok</div>
                <div className="terminal-success"><span>↳</span> 9 command(s), 14 input(s)</div>
              </div>
            </div>
            <div className="visual-stamp">
              <span>BUILT AROUND</span>
              <strong>typed Python</strong>
              <span>CLI · JSON · MCP</span>
            </div>
            <div className="visual-index">FIG. 01 / ONE APP, MANY SURFACES</div>
          </div>
        </section>

        <div className="section-divider">
          <span>THE APP IS THE SOURCE OF TRUTH</span>
          <span>PYTHON FUNCTIONS → COMMANDS</span>
        </div>

        <section className="features-section">
          <div className="features-intro">
            <div>
              <div className="section-kicker">LESS DUPLICATION, CLEARER TOOLS</div>
              <h2>Write the app.<br /><em>Keep every surface in sync.</em></h2>
            </div>
            <p>
              Narthex reflects typed Python declarations into the interfaces
              people and scripts use, without making a second description of
              each command.
            </p>
          </div>
          <div className="feature-grid">
            {features.map(({ number, icon: Icon, title, body }) => (
              <article className="feature" key={number}>
                <div className="feature-top">
                  <span className="feature-icon"><Icon size={21} strokeWidth={1.7} /></span>
                  <span className="feature-number">{number} / 03</span>
                </div>
                <h3>{title}</h3>
                <p>{body}</p>
              </article>
            ))}
          </div>
        </section>

        <section className="scope-strip">
          <div className="scope-mark"><NarthexMark /></div>
          <div className="scope-copy">
            <div className="section-kicker">SMALL ON PURPOSE</div>
            <h2>Terminal commands and MCP tools.</h2>
            <p>Narthex is not an HTTP web framework. Read the current prototype scope before you build around it.</p>
          </div>
          <Link className="scope-link" href="/docs/explanation/scope">
            Read the scope <ArrowUpRight size={16} />
          </Link>
        </section>

        <footer className="home-footer">
          <span><strong>narthex.</strong> &nbsp; A CLI framework where the app is the source of truth.</span>
          <span>PROTOTYPE <span className="footer-dot">●</span> RUST-BACKED</span>
        </footer>
      </div>
    </main>
  );
}

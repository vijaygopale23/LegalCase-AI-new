import { ArrowRight, BriefcaseBusiness, FileText, FolderOpen, LockKeyhole, UserRound } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Brand } from './ui'

export function PublicHome() {
  return <>
    <header className="public-header">
      <div className="site-width public-nav">
        <Brand />
        <nav aria-label="Main navigation" className="site-links">
          <a href="#home" aria-current="page">Home</a><a href="#about">About Us</a><a href="#how">How It Works</a>
        </nav>
        <div className="nav-actions"><Link className="button button-text" to="/citizen/login">Citizen Login</Link><Link className="button button-primary" to="/advocate/login">Advocate Login</Link></div>
      </div>
    </header>
    <main id="home">
      <section className="hero">
        <div className="site-width hero-grid">
          <div className="hero-copy">
            <p className="eyebrow"><span />Legal tools for India</p>
            <h1>A clearer way to<br className="desktop-break" /> manage legal cases.</h1>
            <p className="hero-description">Keep the details of a legal matter in one place. LegalCase-AI gives citizens and advocates separate, private workspaces to start and manage their cases.</p>
            <div className="hero-actions">
              <Link to="/citizen/login" className="button button-primary"><UserRound size={17} aria-hidden="true" /> For citizens <ArrowRight size={17} aria-hidden="true" /></Link>
              <Link to="/advocate/login" className="button button-outline"><BriefcaseBusiness size={17} aria-hidden="true" /> For advocates <ArrowRight size={17} aria-hidden="true" /></Link>
            </div>
          </div>
          <figure className="hero-photo">
            <img src="/courthouse.webp" width="1300" height="975" fetchPriority="high" alt="Sunlit sandstone columns of a fictional Indian courthouse" />
          </figure>
        </div>
      </section>
      <section className="public-section site-width" aria-labelledby="workspaces-heading">
        <div className="section-intro"><h2 id="workspaces-heading">A workspace for each role</h2><p>Start with the tools that fit how you work.</p></div>
        <div className="workspace-directory">
          <article><span className="icon-tile"><UserRound size={22} aria-hidden="true" /></span><div>
            <h3>For citizens</h3><p>Describe what happened, organize supporting documents, and work through evidence gaps and possible next steps.</p>
            <Link className="text-link" to="/citizen/register">Create a citizen account <ArrowRight size={16} aria-hidden="true" /></Link>
          </div></article>
          <article><span className="icon-tile"><BriefcaseBusiness size={22} aria-hidden="true" /></span><div>
            <h3>For advocates</h3><p>Investigate private cases, compare evidence, research eligible sources, and prepare reviewed drafts.</p>
            <Link className="text-link" to="/advocate/register">Create an advocate account <ArrowRight size={16} aria-hidden="true" /></Link>
          </div></article>
        </div>
      </section>
      <section className="how-section" id="how">
        <div className="site-width public-section">
          <div className="section-intro"><h2>How it works</h2></div>
          <div className="how-grid">
            <article><FileText size={23} aria-hidden="true" /><h3>Create an account</h3><p>Choose the citizen or advocate portal and sign in.</p></article>
            <article><FolderOpen size={23} aria-hidden="true" /><h3>Start your case</h3><p>Describe what happened and add records when available. Advocates can also start from documents.</p></article>
            <article><LockKeyhole size={23} aria-hidden="true" /><h3>Review and decide what to share</h3><p>Inspect source passages and select what an invited advocate can see.</p></article>
          </div>
        </div>
      </section>
      <section className="site-width public-section about-grid" id="about">
        <h2>About Us</h2>
        <div><p>LegalCase-AI is an academic project for citizens and advocates in India. It links case findings to their original sources and keeps reported allegations, documentary statements, and professional reviews separate.</p>
          <p>Guided preparation and legal information focus on selected consumer warranty and Maharashtra rental deposit issues. Advocates can compare documents, inspect evidence links, and prepare drafts. Sharing requires a case invitation, and demonstration advocate approvals are made within the project.</p></div>
      </section>
    </main>
    <footer className="public-footer" id="privacy">
      <div className="site-width footer-inner"><Brand /><div><p><strong>Privacy.</strong> Case records are stored locally. You can choose to send fictional interview text or bundled demo excerpts to Gemini. Use fictional information in this academic prototype.</p><p><strong>Legal disclaimer.</strong> The platform is for educational use. For advice on a legal matter, consult a qualified advocate.</p></div></div>
    </footer>
  </>
}

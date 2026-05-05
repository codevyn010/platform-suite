import { Link } from 'react-router-dom';
import { ArrowRight, Users, Briefcase, Zap, Target, CheckCircle2, BarChart3, Search, Sparkles } from 'lucide-react';
import platformLogo from '../assets/platform-logo.png';
import partnerLogo from '../assets/partner_logo (1).svg';

const LandingPage = () => {
  return (
    <div className="min-h-screen bg-white font-sans">
      {/* Navigation */}
      <nav className="bg-white/95 backdrop-blur-md border-b border-gray-100 px-8 py-4 sticky top-0 z-50">
        <div className="max-w-7xl mx-auto flex justify-between items-center">
          <div className="flex items-center cursor-pointer group">
            <img 
              src={platformLogo} 
              alt="Platform Icon" 
              className="h-8 w-auto mr-4 transition-transform group-hover:scale-105" 
            />
            <div className="flex items-center gap-3">
              <span className="text-[22px] font-semibold lowercase tracking-tight text-oxford-blue">
                platform
              </span>
              <div className="h-6 w-[1px] bg-gray-200 mx-1"></div>
              <span className="text-[30px] font-black tracking-tighter text-oxford-blue flex items-baseline">
                Hor
                <span className="relative flex flex-col items-center leading-none">
                  <span className="absolute -top-[3px] w-[6px] h-[6px] bg-brand-green rounded-full shadow-[0_0_6px_rgba(0,255,145,0.4)] z-10"></span>
                  <span className="relative">ı</span> 
                </span>
                zon
              </span>
            </div>
          </div>

          <div className="flex items-center gap-6">
            <img 
              src={partnerLogo} 
              alt="Partner Logo" 
              className="h-10 w-auto" 
            />
            <div className="flex items-center gap-4">
              <Link 
                to="/login" 
                className="text-oxford-blue/60 font-semibold text-sm hover:text-oxford-blue transition-colors"
              >
                Log In
              </Link>
              <Link 
                to="/register" 
                className="px-6 py-2.5 bg-oxford-blue text-white rounded-lg font-semibold text-sm hover:bg-[#003366] transition-all"
              >
                Sign Up
              </Link>
            </div>
          </div>
        </div>
      </nav>

      {/* Hero Section */}
      <section className="relative bg-gradient-to-b from-brand-gray to-white pt-24 pb-32 overflow-hidden">
        <div className="max-w-7xl mx-auto px-8">
          <div className="text-center max-w-4xl mx-auto">
            <div className="inline-block px-4 py-1.5 bg-soft-green rounded-full border border-green-2/20 mb-8">
              <p className="text-green-3 font-semibold text-xs uppercase tracking-[0.2em]">Open-Source Solutions for Economic Opportunity</p>
            </div>
            <h1 className="text-5xl md:text-[4.25rem] font-black text-oxford-blue tracking-tight mb-6 leading-[1.1]">
              Where <span className="text-green-3">Job Seekers</span> and{' '}
              <span className="text-green-3">Employers</span> Connect
            </h1>
            <p className="text-lg text-oxford-blue/50 font-normal mb-10 max-w-2xl mx-auto leading-relaxed">
              Discover your next career opportunity or find the perfect candidate. Powered by AI-driven matching and ESCO taxonomy for smarter connections.
            </p>
            <div className="flex flex-col sm:flex-row gap-3 justify-center items-center">
              <Link 
                to="/register" 
                className="px-8 py-3.5 bg-green-2 text-white rounded-lg font-semibold text-base hover:bg-green-3 transition-all flex items-center gap-2 shadow-lg shadow-green-2/20"
              >
                <span>Get Started</span>
                <ArrowRight className="w-4 h-4" />
              </Link>
              <Link 
                to="/login" 
                className="px-8 py-3.5 bg-white text-oxford-blue rounded-lg font-semibold text-base hover:bg-brand-gray transition-all flex items-center gap-2 border border-border-light"
              >
                <span>Log In</span>
              </Link>
            </div>
          </div>

          {/* Search Bar Preview */}
          <div className="mt-16 max-w-2xl mx-auto">
            <div className="bg-white rounded-xl p-5 shadow-xl shadow-oxford-blue/5 border border-border-light">
              <div className="flex items-center gap-4">
                <Search className="w-5 h-5 text-oxford-blue/30" />
                <input 
                  type="text" 
                  placeholder="Search for jobs, skills, or locations..." 
                  className="flex-1 text-oxford-blue font-medium outline-none bg-transparent placeholder:text-oxford-blue/30 text-sm"
                  disabled
                />
                <button className="px-5 py-2.5 bg-green-2 text-white rounded-lg font-bold text-sm hover:bg-green-3 transition-all">
                  Search
                </button>
              </div>
            </div>
          </div>
        </div>

        {/* Subtle decorative dots — brand style */}
        <div className="absolute top-32 right-16 w-2 h-2 bg-green-2 rounded-full opacity-50"></div>
        <div className="absolute top-48 right-32 w-1.5 h-1.5 bg-green-3 rounded-full opacity-30"></div>
        <div className="absolute bottom-40 left-20 w-2 h-2 bg-green-2 rounded-full opacity-40"></div>
        <div className="absolute bottom-56 left-36 w-1.5 h-1.5 bg-green-3 rounded-full opacity-25"></div>
      </section>

      {/* Stats Section */}
      <section className="bg-oxford-blue py-16">
        <div className="max-w-7xl mx-auto px-8">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-8 text-center">
            <div>
              <div className="text-4xl font-black text-green-2 mb-1">10K+</div>
              <p className="text-white/40 font-medium text-sm">Active Job Seekers</p>
            </div>
            <div className="md:border-x md:border-white/10">
              <div className="text-4xl font-black text-green-2 mb-1">5K+</div>
              <p className="text-white/40 font-medium text-sm">Job Opportunities</p>
            </div>
            <div>
              <div className="text-4xl font-black text-green-2 mb-1">95%</div>
              <p className="text-white/40 font-medium text-sm">Match Accuracy</p>
            </div>
          </div>
        </div>
      </section>

      {/* Value Props - Job Seekers */}
      <section className="py-24 bg-white">
        <div className="max-w-7xl mx-auto px-8">
          <div className="text-center mb-16">
            <p className="text-green-3 font-semibold text-xs uppercase tracking-[0.3em] mb-3">For Job Seekers</p>
            <h2 className="text-3xl md:text-4xl font-black text-oxford-blue tracking-tight mb-4">
              Why Job Seekers Trust Us
            </h2>
            <p className="text-oxford-blue/45 font-normal max-w-xl mx-auto">
              Everything you need to land your next role — faster, smarter, and with full transparency.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
            <FeatureCard
              icon={<Target className="w-6 h-6 text-green-3" />}
              title="AI-Powered Matching"
              description="Get matched with opportunities that align with your skills and preferences using advanced AI algorithms."
            />
            <FeatureCard
              icon={<Zap className="w-6 h-6 text-green-3" />}
              title="ESCO Skills Mapping"
              description="Your skills are automatically mapped to the ESCO taxonomy for better job matching and career insights."
            />
            <FeatureCard
              icon={<CheckCircle2 className="w-6 h-6 text-green-3" />}
              title="No Cover Letters"
              description="Your profile speaks for itself. Apply with one click — no lengthy cover letters required."
            />
            <FeatureCard
              icon={<Sparkles className="w-6 h-6 text-green-3" />}
              title="Transparent Opportunities"
              description="See salary ranges, required skills, and company details upfront before applying."
            />
          </div>
        </div>
      </section>

      {/* Value Props - Employers */}
      <section className="py-24 bg-brand-gray">
        <div className="max-w-7xl mx-auto px-8">
          <div className="text-center mb-16">
            <p className="text-green-3 font-semibold text-xs uppercase tracking-[0.3em] mb-3">For Employers</p>
            <h2 className="text-3xl md:text-4xl font-black text-oxford-blue tracking-tight mb-4">
              Why Employers Choose Us
            </h2>
            <p className="text-oxford-blue/45 font-normal max-w-xl mx-auto">
              Hire smarter with verified candidate profiles, AI-powered screening, and real-time market data.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-8">
            <InfoCard
              icon={<Users className="w-7 h-7 text-green-3" />}
              title="Access to Top Talent"
              description="Tap into a pool of verified, skilled candidates ready to contribute to your organization's success."
              items={['ESCO-verified skill profiles', 'AI-powered candidate matching', 'Comprehensive candidate insights']}
            />
            <InfoCard
              icon={<Zap className="w-7 h-7 text-green-3" />}
              title="Quick Setup"
              description="Get started in minutes. Post jobs, set requirements, and start receiving qualified candidates."
              items={['Post jobs in under 10 minutes', 'Automated candidate screening', 'Real-time match notifications']}
            />
            <InfoCard
              icon={<BarChart3 className="w-7 h-7 text-green-3" />}
              title="Market Intelligence"
              description="Access analytics and insights to understand market trends and make data-driven hiring decisions."
              items={['Skill demand analytics', 'Market gap analysis', 'Sector pressure indices']}
            />
          </div>
        </div>
      </section>

      {/* How It Works */}
      <section className="py-24 bg-white">
        <div className="max-w-7xl mx-auto px-8">
          <div className="text-center mb-16">
            <p className="text-green-3 font-semibold text-xs uppercase tracking-[0.3em] mb-3">Simple Process</p>
            <h2 className="text-3xl md:text-4xl font-black text-oxford-blue tracking-tight mb-4">
              How Horizon Works
            </h2>
            <p className="text-oxford-blue/45 font-normal max-w-xl mx-auto">
              Three simple steps to connect with your next opportunity.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
            <StepCard
              step="1"
              title="Create Your Profile"
              description="Upload your CV or use our Assistant chatbot to build your profile. We'll extract and map your skills automatically."
            />
            <StepCard
              step="2"
              title="Get Matched"
              description="Our AI analyzes your skills, preferences, and experience to find the perfect job matches for you."
            />
            <StepCard
              step="3"
              title="Apply & Connect"
              description="Review your matches, see detailed insights, and apply with one click. Start your next career journey."
            />
          </div>
        </div>
      </section>

      {/* CTA Section */}
      <section className="py-24 bg-oxford-blue text-white relative overflow-hidden">
        <div className="absolute inset-0">
          <div className="absolute top-0 right-0 w-96 h-96 bg-green-3/10 rounded-full blur-3xl -translate-y-1/2 translate-x-1/2"></div>
          <div className="absolute bottom-0 left-0 w-96 h-96 bg-green-3/10 rounded-full blur-3xl translate-y-1/2 -translate-x-1/2"></div>
        </div>
        <div className="max-w-4xl mx-auto px-8 text-center relative z-10">
          <h2 className="text-3xl md:text-5xl font-black mb-6 tracking-tight">
            Ready to Find Your Next Opportunity?
          </h2>
          <p className="text-lg font-normal mb-10 text-white/50 leading-relaxed max-w-2xl mx-auto">
            Join thousands of job seekers and employers already using Horizon to connect and grow.
          </p>
          <div className="flex flex-col sm:flex-row gap-3 justify-center">
            <Link 
              to="/register" 
              className="px-8 py-4 bg-green-2 text-white rounded-lg font-bold text-base hover:bg-green-3 transition-all flex items-center justify-center gap-2 shadow-lg shadow-green-2/25"
            >
              <span>Get Started Free</span>
              <ArrowRight className="w-5 h-5" />
            </Link>
            <Link 
              to="/login" 
              className="px-8 py-4 bg-transparent border border-white/20 text-white rounded-lg font-semibold text-base hover:border-white/50 transition-all"
            >
              Log In
            </Link>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="bg-[#001a38] text-white py-14">
        <div className="max-w-7xl mx-auto px-8">
          <div className="grid grid-cols-1 md:grid-cols-4 gap-10 mb-10">
            <div>
              <div className="flex items-center gap-3 mb-4">
                <img src={platformLogo} alt="Platform" className="h-6 w-auto" />
                <span className="text-lg font-bold tracking-tight">Opportunity Platform</span>
              </div>
              <p className="text-sm text-white/40 leading-relaxed">
                Open-source solutions connecting talent with opportunity through AI-powered matching.
              </p>
            </div>
            <div>
              <h4 className="font-semibold mb-4 text-sm text-white/70">For Job Seekers</h4>
              <ul className="space-y-2.5 text-sm text-white/35">
                <li><Link to="/register" className="hover:text-green-2 transition-colors">Sign Up</Link></li>
                <li><Link to="/login" className="hover:text-green-2 transition-colors">Log In</Link></li>
                <li><a href="#" className="hover:text-green-2 transition-colors">Browse Jobs</a></li>
              </ul>
            </div>
            <div>
              <h4 className="font-semibold mb-4 text-sm text-white/70">For Employers</h4>
              <ul className="space-y-2.5 text-sm text-white/35">
                <li><a href="#" className="hover:text-green-2 transition-colors">Post a Job</a></li>
                <li><a href="#" className="hover:text-green-2 transition-colors">Find Candidates</a></li>
                <li><a href="#" className="hover:text-green-2 transition-colors">Pricing</a></li>
              </ul>
            </div>
            <div>
              <h4 className="font-semibold mb-4 text-sm text-white/70">Company</h4>
              <ul className="space-y-2.5 text-sm text-white/35">
                <li><a href="https://www.example.com/" target="_blank" rel="noopener noreferrer" className="hover:text-green-2 transition-colors">About</a></li>
                <li><a href="https://www.example.com/the-latest" target="_blank" rel="noopener noreferrer" className="hover:text-green-2 transition-colors">Blog</a></li>
                <li><a href="https://www.example.com/contact-us" target="_blank" rel="noopener noreferrer" className="hover:text-green-2 transition-colors">Contact</a></li>
              </ul>
            </div>
          </div>
          <div className="border-t border-white/10 pt-8 text-center text-sm text-white/30">
            <p>© {new Date().getFullYear()} Opportunity Platform. All rights reserved.</p>
          </div>
        </div>
      </footer>
    </div>
  );
};

/* ── Reusable Card Components ── */

const FeatureCard = ({ icon, title, description }) => (
  <div className="bg-white p-7 rounded-xl border border-border-light hover:border-green-2/30 hover:shadow-md transition-all duration-200 group">
    <div className="w-11 h-11 bg-soft-green rounded-lg flex items-center justify-center mb-5 group-hover:scale-105 transition-transform">
      {icon}
    </div>
    <h3 className="text-lg font-bold text-oxford-blue mb-2">{title}</h3>
    <p className="text-oxford-blue/45 text-sm leading-relaxed">{description}</p>
  </div>
);

const InfoCard = ({ icon, title, description, items }) => (
  <div className="bg-white p-8 rounded-xl border border-border-light hover:border-green-2/30 hover:shadow-lg transition-all duration-200">
    <div className="w-14 h-14 bg-soft-green rounded-xl flex items-center justify-center mb-6">
      {icon}
    </div>
    <h3 className="text-xl font-bold text-oxford-blue mb-3">{title}</h3>
    <p className="text-oxford-blue/45 text-sm leading-relaxed mb-5">{description}</p>
    <ul className="space-y-2.5">
      {items.map((item, i) => (
        <li key={i} className="flex items-center gap-2.5 text-oxford-blue/55 text-sm">
          <CheckCircle2 className="w-4 h-4 text-green-2 flex-shrink-0" />
          <span>{item}</span>
        </li>
      ))}
    </ul>
  </div>
);

const StepCard = ({ step, title, description }) => (
  <div className="text-center">
    <div className="w-16 h-16 bg-oxford-blue rounded-full flex items-center justify-center mx-auto mb-6">
      <span className="text-2xl font-black text-green-2">{step}</span>
    </div>
    <h3 className="text-xl font-bold text-oxford-blue mb-3">{title}</h3>
    <p className="text-oxford-blue/45 text-sm leading-relaxed">{description}</p>
  </div>
);

export default LandingPage;

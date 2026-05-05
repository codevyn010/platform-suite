import React, { useState, useEffect } from 'react';
import { getUserProfile } from '../api/seekers';
import { useAuth } from '../context/AuthContext';
import Navbar from '../components/Navbar';
import ProfileForm from '../components/ProfileForm';
import RecommendationsView from '../components/RecommendationsView';
import SavedJobsView from '../components/SavedJobsView';
import OnboardingView from '../components/OnboardingView';
import { 
  Loader2, Briefcase, Bookmark, User, 
  MapPin, Sparkles, ChevronRight, CheckCircle
} from 'lucide-react';

const SIDEBAR_ITEMS = [
  { id: 'jobs', label: 'Recommendations', icon: Briefcase },
  { id: 'saved', label: 'Saved', icon: Bookmark },
  { id: 'profile', label: 'Profile', icon: User },
];

const SeekerDashboard = () => {
  const { user } = useAuth();
  const [profileData, setProfileData] = useState(null);
  const [checking, setChecking] = useState(true);
  const [activeTab, setActiveTab] = useState('jobs');
  const [savedJobs, setSavedJobs] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem('saved_jobs') || '[]');
    } catch { return []; }
  });

  const firstName = user?.full_name?.split(' ')[0] || 'there';

  useEffect(() => {
    checkProfileState();
  }, []);

  useEffect(() => {
    localStorage.setItem('saved_jobs', JSON.stringify(savedJobs));
  }, [savedJobs]);

  const checkProfileState = async () => {
    try {
      const profile = await getUserProfile();
      setProfileData(profile);
    } catch (err) {
      setProfileData(null);
    } finally {
      setChecking(false);
    }
  };

  const hasSkills = profileData?.has_mapped_skills || profileData?.has_skills_vector;
  const hasPreferences = !!profileData?.preference_vector;
  const isFullyOnboarded = hasSkills && hasPreferences;

  const handleOnboardingComplete = () => {
    checkProfileState();
    setActiveTab('jobs');
  };

  const handleSaveJob = (job) => {
    setSavedJobs(prev => {
      const exists = prev.some(j => j.uuid === job.uuid);
      if (exists) {
        return prev.filter(j => j.uuid !== job.uuid);
      }
      return [...prev, { ...job, savedAt: new Date().toISOString() }];
    });
  };

  const isJobSaved = (uuid) => savedJobs.some(j => j.uuid === uuid);

  const handleProfileUpdated = () => {
    checkProfileState();
    setActiveTab('jobs');
  };

  // Profile completeness
  const getProfileCompleteness = () => {
    if (!profileData) return { percent: 0, steps: [] };
    const steps = [
      { label: 'Account', done: true },
      { label: 'Skills', done: hasSkills },
      { label: 'Preferences', done: !!profileData.preference_vector },
    ];
    const done = steps.filter(s => s.done).length;
    return { percent: Math.round((done / steps.length) * 100), steps };
  };

  const skillCount = (profileData?.mapped_skills_count || 0) + (profileData?.skills_vector_count || 0);

  // Loading
  if (checking) {
    return (
      <div className="min-h-screen bg-brand-gray font-sans">
        <Navbar />
        <div className="flex items-center justify-center py-32">
          <div className="text-center">
            <Loader2 className="w-8 h-8 text-green-2 animate-spin mx-auto mb-4" />
            <p className="text-oxford-blue/50 font-medium text-sm">Setting up your experience...</p>
          </div>
        </div>
      </div>
    );
  }

  const { percent, steps } = getProfileCompleteness();

  return (
    <div className="min-h-screen bg-brand-gray font-sans text-oxford-blue">
      <Navbar />
      
      {/* Profile Completeness Bar */}
      {percent < 100 && (
        <div className="bg-white border-b border-border-light">
          <div className="max-w-7xl mx-auto px-6">
            <div className="flex gap-1 pt-2">
              {steps.map((s, i) => (
                <div key={i} className={`h-1 flex-1 rounded-full ${s.done ? 'bg-green-2' : 'bg-border-light'}`} />
              ))}
            </div>
            <div className="flex items-center justify-between py-2.5">
              <div className="flex items-center gap-2">
                <p className="text-xs font-medium text-oxford-blue/50">
                  Complete your profile to get better matches
                </p>
                <span className="text-[10px] font-bold text-oxford-blue/25">
                  {steps.filter(s => !s.done).length} step{steps.filter(s => !s.done).length !== 1 ? 's' : ''} remaining
                </span>
              </div>
              <button
                onClick={() => setActiveTab('profile')}
                className="text-xs font-semibold text-green-2 hover:text-green-3 transition-colors flex items-center gap-1"
              >
                Update now <ChevronRight className="w-3 h-3" />
              </button>
            </div>
          </div>
        </div>
      )}

      <div className="flex max-w-7xl mx-auto">
        {/* Left Sidebar */}
        <aside className="w-20 lg:w-56 flex-shrink-0 border-r border-border-light bg-white min-h-[calc(100vh-64px)] sticky top-16">
          <div className="py-6">
            {/* User avatar & name (desktop) */}
            <div className="hidden lg:flex items-center gap-3 px-5 mb-6">
              <div className="w-10 h-10 bg-oxford-blue rounded-xl flex items-center justify-center text-white font-bold text-sm">
                {firstName.charAt(0).toUpperCase()}
              </div>
              <div className="min-w-0">
                <p className="text-sm font-bold text-oxford-blue truncate">{user?.full_name || firstName}</p>
                <div className="flex items-center gap-1 text-[10px] text-oxford-blue/30 font-medium">
                  {profileData?.city && (
                    <span className="flex items-center gap-0.5">
                      <MapPin className="w-2.5 h-2.5" />
                      {profileData.city}
                    </span>
                  )}
                </div>
              </div>
            </div>

            {/* Mobile avatar */}
            <div className="lg:hidden flex justify-center mb-4">
              <div className="w-10 h-10 bg-oxford-blue rounded-xl flex items-center justify-center text-white font-bold text-sm">
                {firstName.charAt(0).toUpperCase()}
              </div>
            </div>

            <div className="hidden lg:block border-t border-border-light mx-5 mb-4"></div>

            {/* Nav items */}
            <nav className="space-y-1 px-2 lg:px-3">
              {SIDEBAR_ITEMS.map(item => {
                const Icon = item.icon;
                const isActive = activeTab === item.id;
                const savedCount = item.id === 'saved' ? savedJobs.length : 0;

                return (
                  <button
                    key={item.id}
                    onClick={() => setActiveTab(item.id)}
                    className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-xl transition-all text-left group ${
                      isActive
                        ? 'bg-soft-green text-green-3'
                        : 'text-oxford-blue/40 hover:text-oxford-blue/70 hover:bg-brand-gray'
                    }`}
                  >
                    <Icon className={`w-5 h-5 flex-shrink-0 ${isActive ? 'text-green-2' : ''}`} />
                    <span className="hidden lg:inline text-sm font-semibold">{item.label}</span>
                    {savedCount > 0 && item.id === 'saved' && (
                      <span className={`hidden lg:flex ml-auto w-5 h-5 text-[10px] font-bold rounded-full items-center justify-center ${
                        isActive ? 'bg-green-2 text-white' : 'bg-border-light text-oxford-blue/40'
                      }`}>
                        {savedCount}
                      </span>
                    )}
                  </button>
                );
              })}
            </nav>

            {/* Skills count (desktop) */}
            {skillCount > 0 && (
              <div className="hidden lg:block mt-6 mx-5 pt-4 border-t border-border-light">
                <div className="flex items-center gap-2 text-[11px] text-oxford-blue/30 font-medium">
                  <Sparkles className="w-3.5 h-3.5 text-green-2" />
                  <span>{skillCount} skills mapped</span>
                </div>
              </div>
            )}
          </div>
        </aside>

        {/* Main Content Area */}
        <main className="flex-1 min-w-0 px-6 py-6">
          {activeTab === 'jobs' && (
            isFullyOnboarded ? (
              <RecommendationsView
                profileData={profileData}
                onSaveJob={handleSaveJob}
                isJobSaved={isJobSaved}
                onEditProfile={() => setActiveTab('profile')}
              />
            ) : (
              <OnboardingView onComplete={handleOnboardingComplete} />
            )
          )}

          {activeTab === 'saved' && (
            <SavedJobsView
              savedJobs={savedJobs}
              onRemoveJob={(uuid) => setSavedJobs(prev => prev.filter(j => j.uuid !== uuid))}
              onViewJobs={() => setActiveTab('jobs')}
            />
          )}

          {activeTab === 'profile' && (
            <div className="max-w-2xl">
              {/* Skills Section */}
              {(profileData?.mapped_skill_labels?.length > 0 || profileData?.top_skill_labels?.length > 0) && (
                <div className="mb-6">
                  <div className="flex items-center justify-between mb-4">
                    <div>
                      <h2 className="text-xl font-bold text-oxford-blue">Your Skills</h2>
                      <p className="text-sm text-oxford-blue/40 font-medium mt-0.5">
                        {skillCount} skills mapped to ESCO taxonomy
                      </p>
                    </div>
                    <div className="flex items-center gap-1 text-[11px] text-green-2 font-semibold">
                      <CheckCircle className="w-3.5 h-3.5" />
                      Verified
                    </div>
                  </div>
                  <div className="bg-white rounded-xl border border-border-light p-5">
                    <div className="flex flex-wrap gap-2">
                      {[...(profileData.mapped_skill_labels || []), ...(profileData.top_skill_labels || [])]
                        .filter((v, i, a) => a.indexOf(v) === i)
                        .map((label, idx) => (
                          <span
                            key={idx}
                            className="px-3 py-1.5 bg-soft-green text-green-3 rounded-lg text-xs font-semibold border border-green-2/20"
                          >
                            {label}
                          </span>
                        ))
                      }
                    </div>
                  </div>
                </div>
              )}

              {/* Preferences Section */}
              <div className="mb-6">
                <h2 className="text-xl font-bold text-oxford-blue">Preferences</h2>
                <p className="text-sm text-oxford-blue/40 font-medium mt-1">
                  Update your location and preferences to get better job matches.
                </p>
              </div>
              <ProfileForm onComplete={handleProfileUpdated} />
            </div>
          )}
        </main>
      </div>
    </div>
  );
};

export default SeekerDashboard;

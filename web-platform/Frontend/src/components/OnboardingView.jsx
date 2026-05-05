import { useState } from 'react';
import ProfileForm from './ProfileForm';
import { MessageSquare, FileText, ArrowRight, CheckCircle, Upload, Sparkles, Star, Shield } from 'lucide-react';
import { uploadCv } from '../api/seekers';

const STEPS = [
  { key: 1, label: 'Skills Profile' },
  { key: 2, label: 'Review' },
  { key: 3, label: 'Preferences' },
  { key: 4, label: 'Done' },
];

const OnboardingView = ({ onComplete }) => {
  const [step, setStep] = useState(1);
  const [cvFile, setCvFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState('Processing CV...');
  const [mappedSkills, setMappedSkills] = useState(null);

  const handleAssistantClick = () => {
    window.open('https://example.com/landing', '_blank');
  };

  const handleAssistantDone = () => {
    setStep(3);
  };

  const handleCvFileChange = (e) => {
    const file = e.target.files[0];
    if (file) {
      setCvFile(file);
      setMappedSkills(null);
    }
  };

  const handleCvUpload = async () => {
    if (!cvFile) return;

    setUploading(true);
    setUploadProgress('Reading your CV...');

    const progressSteps = [
      { delay: 3000, text: 'Extracting your skills...' },
      { delay: 6000, text: 'Mapping to ESCO taxonomy...' },
      { delay: 8000, text: 'Almost there...' }
    ];

    const progressTimers = progressSteps.map((s) =>
      setTimeout(() => setUploadProgress(s.text), s.delay)
    );

    try {
      const response = await uploadCv(cvFile);
      progressTimers.forEach(timer => clearTimeout(timer));

      if (response.success) {
        setUploadProgress('Done!');
        if (response.mapped_skills && response.mapped_skills.length > 0) {
          setMappedSkills(response.mapped_skills);
        }
        setTimeout(() => {
          setUploading(false);
          setStep(2);
        }, 600);
      } else {
        throw new Error(response.message || 'CV upload failed');
      }
    } catch (error) {
      progressTimers.forEach(timer => clearTimeout(timer));
      setUploading(false);
      setUploadProgress('Processing CV...');
      alert(`Error: ${error.message || 'Failed to upload CV. Please try again.'}`);
    }
  };

  return (
    <div>
      {/* Header */}
      <div className="mb-5">
        <h2 className="text-xl font-bold text-oxford-blue">Job Recommendations</h2>
        <p className="text-sm text-oxford-blue/35 font-medium mt-0.5">
          Complete your profile to see personalized recommendations
        </p>
      </div>

      {/* Step Indicator Bar */}
      <div className="bg-white rounded-full border border-border-light px-5 py-3 mb-8 shadow-sm">
        <div className="flex items-center justify-center gap-0">
          {STEPS.map((s, idx) => (
            <div key={s.key} className="flex items-center">
              <span className={`text-xs font-semibold transition-all whitespace-nowrap flex items-center gap-1 ${
                s.key === 4 && step >= 4
                  ? 'text-green-2'
                  : step === s.key
                    ? 'text-oxford-blue font-bold'
                    : step > s.key
                      ? 'text-green-2'
                      : 'text-oxford-blue/25'
              }`}>
                {(step > s.key || (s.key === 4 && step >= 4)) && <CheckCircle className="w-3.5 h-3.5" />}
                {s.label}
              </span>
              {idx < STEPS.length - 1 && (
                <span className={`mx-3 w-6 h-px ${step > s.key ? 'bg-green-2' : 'bg-border-light'}`} />
              )}
            </div>
          ))}
        </div>
      </div>

      {/* STEP 1: Choose Method */}
      {step === 1 && (
        <div className="space-y-6">
          <div className="bg-white rounded-xl border border-border-light p-8 text-center">
            <div className="w-12 h-12 bg-soft-green rounded-xl flex items-center justify-center mx-auto mb-4">
              <Sparkles className="w-6 h-6 text-green-2" />
            </div>
            <h3 className="text-lg font-bold text-oxford-blue mb-2">
              Let's discover your skills
            </h3>
            <p className="text-sm text-oxford-blue/40 font-medium max-w-md mx-auto">
              Choose how you'd like to build your profile — we'll match you with the best opportunities.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {/* Assistant */}
            <div className="relative bg-white rounded-xl p-6 border border-border-light hover:border-green-2/40 hover:shadow-md transition-all">
              <div className="absolute -top-2.5 left-5">
                <span className="inline-flex items-center gap-1 px-2.5 py-0.5 bg-green-2 text-white text-[9px] font-bold uppercase tracking-wider rounded-full">
                  <Star className="w-2.5 h-2.5" /> Recommended
                </span>
              </div>

              <div className="flex items-center gap-3 mb-4 mt-1">
                <div className="w-10 h-10 bg-soft-green rounded-lg flex items-center justify-center">
                  <MessageSquare className="w-5 h-5 text-green-3" />
                </div>
                <div>
                  <h3 className="text-sm font-bold text-oxford-blue">Chat with Assistant</h3>
                  <p className="text-[11px] text-oxford-blue/30 font-medium">5 min AI conversation</p>
                </div>
              </div>

              <p className="text-xs text-oxford-blue/40 leading-relaxed mb-4">
                Our AI understands all types of experience — including informal work that CVs miss.
              </p>

              <div className="space-y-2">
                <button
                  onClick={handleAssistantClick}
                  className="w-full py-3 bg-green-2 text-white rounded-lg font-semibold text-xs hover:bg-green-3 transition-all flex items-center justify-center gap-2 shadow-sm"
                >
                  <MessageSquare className="w-3.5 h-3.5" />
                  Start Conversation
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
                <button
                  onClick={handleAssistantDone}
                  className="w-full py-2 text-[11px] text-oxford-blue/30 hover:text-green-3 font-semibold transition-colors"
                >
                  I've already completed this
                </button>
              </div>

              <div className="mt-4 pt-4 border-t border-border-light flex items-center gap-1.5 text-[11px] text-oxford-blue/25">
                <Shield className="w-3 h-3 text-green-2" />
                <span>Recognizes skills from all types of work</span>
              </div>
            </div>

            {/* CV Upload */}
            <div className="bg-white rounded-xl p-6 border border-border-light hover:border-green-2/40 hover:shadow-md transition-all">
              <div className="flex items-center gap-3 mb-4 mt-1">
                <div className="w-10 h-10 bg-soft-green rounded-lg flex items-center justify-center">
                  <FileText className="w-5 h-5 text-green-3" />
                </div>
                <div>
                  <h3 className="text-sm font-bold text-oxford-blue">Upload Your CV</h3>
                  <p className="text-[11px] text-oxford-blue/30 font-medium">PDF, DOC, or DOCX</p>
                </div>
              </div>

              <p className="text-xs text-oxford-blue/40 leading-relaxed mb-4">
                Upload your CV and we'll extract your skills and map them to global standards.
              </p>

              <div className={`border-2 border-dashed rounded-lg p-4 text-center transition-colors mb-3 ${
                cvFile ? 'border-green-2/40 bg-soft-green/30' : 'border-border-light bg-brand-gray/50 hover:border-green-2/30'
              }`}>
                <input
                  type="file"
                  id="cv-upload-onboard"
                  accept=".pdf,.doc,.docx"
                  onChange={handleCvFileChange}
                  className="hidden"
                />
                <label htmlFor="cv-upload-onboard" className="cursor-pointer flex flex-col items-center gap-1.5">
                  {cvFile ? (
                    <>
                      <CheckCircle className="w-6 h-6 text-green-2" />
                      <p className="text-xs font-semibold text-oxford-blue">{cvFile.name}</p>
                      <p className="text-[10px] text-oxford-blue/30">Click to change</p>
                    </>
                  ) : (
                    <>
                      <Upload className="w-6 h-6 text-oxford-blue/20" />
                      <p className="text-xs font-semibold text-oxford-blue/50">Click to choose file</p>
                      <p className="text-[10px] text-oxford-blue/25">Max 10MB</p>
                    </>
                  )}
                </label>
              </div>

              {cvFile && (
                <button
                  onClick={handleCvUpload}
                  disabled={uploading}
                  className="w-full py-3 bg-green-2 text-white rounded-lg font-semibold text-xs hover:bg-green-3 disabled:opacity-50 disabled:cursor-not-allowed transition-all flex items-center justify-center gap-2 shadow-sm"
                >
                  {uploading ? (
                    <>
                      <div className="w-3.5 h-3.5 border-2 border-white/40 border-t-white rounded-full animate-spin"></div>
                      <span>{uploadProgress}</span>
                    </>
                  ) : (
                    <>
                      <Sparkles className="w-3.5 h-3.5" />
                      Upload & Extract Skills
                    </>
                  )}
                </button>
              )}

              <div className="mt-4 pt-4 border-t border-border-light flex items-center gap-1.5 text-[11px] text-oxford-blue/25">
                <Shield className="w-3 h-3 text-green-2" />
                <span>Auto-mapped to ESCO taxonomy</span>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* STEP 2: Skills Review */}
      {step === 2 && mappedSkills && mappedSkills.length > 0 && (
        <div className="space-y-6">
          <div className="bg-white rounded-xl border border-border-light p-8 text-center">
            <div className="w-12 h-12 bg-soft-green rounded-xl flex items-center justify-center mx-auto mb-3">
              <CheckCircle className="w-6 h-6 text-green-2" />
            </div>
            <h3 className="text-lg font-bold text-oxford-blue mb-1">We found your skills</h3>
            <p className="text-xs text-oxford-blue/35 font-medium">
              {mappedSkills.filter(s => s.mapped_entity?.label).length} skills extracted and mapped to global standards.
            </p>
          </div>

          <div className="bg-white rounded-xl border border-border-light p-6">
            <div className="flex flex-wrap gap-2 justify-center">
              {mappedSkills.map((skill, index) => {
                const escoLabel = skill.mapped_entity?.label;
                if (!escoLabel) return null;
                const similarity = skill.similarity_score ? Math.round(skill.similarity_score * 100) : 0;
                const originalSkill = skill.original_skill || 'N/A';

                return (
                  <div key={index} className="relative group">
                    <span className="inline-block px-3 py-1.5 bg-soft-green text-green-3 rounded-lg text-xs font-semibold border border-green-2/20 cursor-help hover:bg-light-green hover:border-green-2/40 transition-all">
                      {escoLabel}
                    </span>
                    <div className="absolute bottom-full left-1/2 transform -translate-x-1/2 mb-2 w-48 p-2.5 bg-oxford-blue text-white rounded-lg text-[10px] opacity-0 invisible group-hover:opacity-100 group-hover:visible transition-all duration-200 z-50 shadow-xl">
                      <p className="text-white/50 text-[9px] uppercase tracking-wider mb-0.5">From your CV</p>
                      <p className="font-semibold mb-1.5">{originalSkill}</p>
                      <div className="flex items-center justify-between pt-1.5 border-t border-white/10">
                        <span className="text-white/50">Confidence</span>
                        <span className="font-bold text-green-2">{similarity}%</span>
                      </div>
                      <div className="absolute top-full left-1/2 -translate-x-1/2 -mt-1 w-2 h-2 bg-oxford-blue rotate-45"></div>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="text-center space-y-2">
            <button
              onClick={() => setStep(3)}
              className="px-8 py-3 bg-green-2 text-white rounded-lg font-semibold text-sm hover:bg-green-3 transition-all flex items-center justify-center gap-2 shadow-sm mx-auto"
            >
              Looks good — continue
              <ArrowRight className="w-4 h-4" />
            </button>
            <button
              onClick={() => { setStep(1); setCvFile(null); setMappedSkills(null); }}
              className="text-xs text-oxford-blue/25 hover:text-oxford-blue/50 font-medium transition-colors"
            >
              Upload a different CV
            </button>
          </div>
        </div>
      )}

      {/* STEP 3: Preferences */}
      {step === 3 && (
        <div className="space-y-5">
          <div className="text-center">
            <h3 className="text-lg font-bold text-oxford-blue mb-1">
              Almost there — tell us what matters to you
            </h3>
            <p className="text-xs text-oxford-blue/35 font-medium max-w-md mx-auto">
              This helps us find jobs that truly fit. You can always change these later.
            </p>
          </div>
          <div className="max-w-2xl mx-auto">
            <ProfileForm onComplete={onComplete} />
          </div>
        </div>
      )}
    </div>
  );
};

export default OnboardingView;

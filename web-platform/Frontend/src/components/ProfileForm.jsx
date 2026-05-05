import React, { useState, useEffect } from 'react';
import { getUserProfile, updateUserProfile } from '../api/seekers';
import { TrendingUp, DollarSign, Briefcase, Users, Heart, Zap } from 'lucide-react';

const ProfileForm = ({ onComplete, initialData = null }) => {
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  
  // Form state
  const [preferences, setPreferences] = useState({
    earnings_per_month: 70,
    task_content: 70,
    physical_demand: 50,
    work_flexibility: 70,
    social_interaction: 50,
    career_growth: 70,
    social_meaning: 50
  });

  useEffect(() => {
    if (initialData) {
      if (initialData.preference_vector) {
        const prefs = initialData.preference_vector;
        setPreferences({
          earnings_per_month: Math.round((prefs.earnings_per_month || 0.7) * 100),
          task_content: Math.round((prefs.task_content || 0.7) * 100),
          physical_demand: Math.round((prefs.physical_demand || 0.5) * 100),
          work_flexibility: Math.round((prefs.work_flexibility || 0.7) * 100),
          social_interaction: Math.round((prefs.social_interaction || 0.5) * 100),
          career_growth: Math.round((prefs.career_growth || 0.7) * 100),
          social_meaning: Math.round((prefs.social_meaning || 0.5) * 100)
        });
      }
    } else {
      loadProfile();
    }
  }, [initialData]);

  const loadProfile = async () => {
    try {
      setLoading(true);
      const profile = await getUserProfile();
      if (profile.preference_vector) {
        const prefs = profile.preference_vector;
        setPreferences({
          earnings_per_month: Math.round((prefs.earnings_per_month || 0.7) * 100),
          task_content: Math.round((prefs.task_content || 0.7) * 100),
          physical_demand: Math.round((prefs.physical_demand || 0.5) * 100),
          work_flexibility: Math.round((prefs.work_flexibility || 0.7) * 100),
          social_interaction: Math.round((prefs.social_interaction || 0.5) * 100),
          career_growth: Math.round((prefs.career_growth || 0.7) * 100),
          social_meaning: Math.round((prefs.social_meaning || 0.5) * 100)
        });
      }
    } catch (err) {
      // Continue with defaults
    } finally {
      setLoading(false);
    }
  };

  const handlePreferenceChange = (key, value) => {
    setPreferences(prev => ({
      ...prev,
      [key]: parseInt(value)
    }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    
    try {
      setSaving(true);
      setError(null);

      const preference_vector = {
        earnings_per_month: preferences.earnings_per_month / 100,
        task_content: preferences.task_content / 100,
        physical_demand: preferences.physical_demand / 100,
        work_flexibility: preferences.work_flexibility / 100,
        social_interaction: preferences.social_interaction / 100,
        career_growth: preferences.career_growth / 100,
        social_meaning: preferences.social_meaning / 100
      };

      await updateUserProfile({
        preference_vector
      });

      if (onComplete) {
        onComplete();
      }
    } catch (err) {
      setError(err.message || 'Failed to save. Please try again.');
    } finally {
      setSaving(false);
    }
  };

  const preferenceLabels = {
    earnings_per_month: { label: 'Earnings', icon: DollarSign, low: 'Lower Pay', high: 'Higher Pay' },
    task_content: { label: 'Task Content', icon: Briefcase, low: 'Routine', high: 'Creative' },
    physical_demand: { label: 'Physical Demand', icon: Zap, low: 'Light', high: 'Heavy' },
    work_flexibility: { label: 'Flexibility', icon: TrendingUp, low: 'Fixed', high: 'Flexible' },
    social_interaction: { label: 'Social', icon: Users, low: 'Solo', high: 'Team' },
    career_growth: { label: 'Growth', icon: TrendingUp, low: 'Stable', high: 'Growth' },
    social_meaning: { label: 'Purpose', icon: Heart, low: 'Less', high: 'More' }
  };

  if (loading) {
    return (
      <div className="text-center py-12">
        <div className="w-6 h-6 border-2 border-green-2 border-t-transparent rounded-full animate-spin mx-auto mb-3"></div>
        <p className="text-oxford-blue/40 font-medium text-sm">Loading your preferences...</p>
      </div>
    );
  }

  return (
    <div className="bg-white rounded-2xl border border-border-light p-8 shadow-sm">
      <form onSubmit={handleSubmit} className="space-y-8">
        {/* Preferences — Compact sliders */}
        <div>
          <div className="flex items-center gap-2 mb-1">
            <Heart className="w-4 h-4 text-green-2" />
            <h4 className="text-sm font-bold text-oxford-blue">What matters most to you?</h4>
          </div>
          <p className="text-xs text-oxford-blue/30 font-medium mb-5 ml-6">
            Adjust the sliders — this helps us find jobs that fit your lifestyle.
          </p>
          
          <div className="space-y-5">
            {Object.entries(preferenceLabels).map(([key, { label, icon: Icon, low, high }]) => (
              <div key={key} className="group">
                <div className="flex items-center justify-between mb-1.5">
                  <div className="flex items-center gap-2">
                    <Icon className="w-3.5 h-3.5 text-green-3/60" />
                    <label className="text-xs font-semibold text-oxford-blue/70">{label}</label>
                  </div>
                  <span className="text-xs font-bold text-green-2">{preferences[key]}%</span>
                </div>
                <div className="flex items-center gap-3">
                  <span className="text-[10px] font-medium text-oxford-blue/25 w-14 text-right">{low}</span>
                  <input
                    type="range"
                    min="0"
                    max="100"
                    value={preferences[key]}
                    onChange={(e) => handlePreferenceChange(key, e.target.value)}
                    className="flex-1 h-1.5 rounded-lg appearance-none cursor-pointer"
                    style={{
                      background: `linear-gradient(to right, #26B87D 0%, #26B87D ${preferences[key]}%, #E5E7EB ${preferences[key]}%, #E5E7EB 100%)`
                    }}
                  />
                  <span className="text-[10px] font-medium text-oxford-blue/25 w-14">{high}</span>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Error */}
        {error && (
          <div className="bg-red-50 border border-red-200 rounded-xl px-4 py-3">
            <p className="text-red-600 font-medium text-sm">{error}</p>
          </div>
        )}

        {/* Submit */}
        <div className="pt-2">
          <button
            type="submit"
            disabled={saving}
            className="w-full py-4 bg-green-2 text-white rounded-xl font-semibold text-base hover:bg-green-3 disabled:opacity-50 disabled:cursor-not-allowed transition-all flex items-center justify-center gap-2 shadow-lg shadow-green-2/15"
          >
            {saving ? (
              <>
                <div className="w-4 h-4 border-2 border-white/40 border-t-white rounded-full animate-spin"></div>
                Saving...
              </>
            ) : (
              <>
                Save Preferences
              </>
            )}
          </button>
        </div>
      </form>
    </div>
  );
};

export default ProfileForm;

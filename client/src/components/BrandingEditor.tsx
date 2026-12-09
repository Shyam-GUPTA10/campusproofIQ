import React, { useEffect, useState } from 'react';
import { Image, Palette, Trash2 } from 'lucide-react';
import { apiRequest } from '../lib/api';
import { Button, ErrorNote, Loading, formatTime, inputClass } from './admin/ui';

const HEX = /^#[0-9A-Fa-f]{6}$/;

/** College name, logo and colours. The backend restricts College Admins to their own college and audits every change. */
export const BrandingEditor: React.FC<{ collegeId: number; onSaved?: (branding: any) => void }> = ({ collegeId, onSaved }) => {
  const [branding, setBranding] = useState<any>(null);
  const [name, setName] = useState('');
  const [primary, setPrimary] = useState('#F05A28');
  const [accent, setAccent] = useState('#1F7A4D');
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const apply = (b: any, saved = false) => {
    setBranding(b);
    setName(b.name);
    setPrimary(b.primaryColor);
    setAccent(b.accentColor);
    if (saved) onSaved?.(b);
  };

  useEffect(() => {
    setBranding(null);
    setError('');
    apiRequest(`/api/colleges/${collegeId}/branding`).then((b) => apply(b)).catch((err) => setError(err.message));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [collegeId]);

  const run = async (label: string, request: () => Promise<any>, done: string) => {
    setBusy(label);
    setError('');
    setNotice('');
    try {
      apply(await request(), true);
      setNotice(done);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy('');
    }
  };

  if (!branding && error) return <ErrorNote message={error} />;
  if (!branding) return <Loading label="Loading branding..." />;

  return (
    <div className="space-y-4">
      {error && <ErrorNote message={error} />}
      {notice && <div role="status" className="text-xs px-3 py-2 rounded-lg bg-[#1F7A4D]/10 text-[#1F7A4D]">{notice}</div>}

      <div className="flex items-center gap-3 p-3 rounded-xl border border-[#DFD7C8]" style={{ background: `${primary}14` }}>
        {branding.logoUrl ? (
          <img src={branding.logoUrl} alt={`${branding.name} logo`} className="w-12 h-12 rounded-xl object-contain bg-white border border-[#DFD7C8]" />
        ) : (
          <div className="w-12 h-12 rounded-xl flex items-center justify-center text-white font-bold" style={{ background: primary }}>
            {branding.code?.slice(0, 2)}
          </div>
        )}
        <div>
          <div className="text-sm font-bold text-[#17151B]">{name || branding.name}</div>
          <div className="text-[11px]" style={{ color: accent }}>
            Preview • tenant #{branding.collegeId} ({branding.code})
          </div>
        </div>
      </div>

      <form
        className="grid grid-cols-1 md:grid-cols-3 gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          run('save', () => apiRequest(`/api/colleges/${collegeId}/branding`, {
            method: 'PUT',
            body: JSON.stringify({ name, primaryColor: primary, accentColor: accent }),
          }), 'Branding saved.');
        }}
      >
        <label className="text-[11px] text-[#6A6158] space-y-1 md:col-span-3">
          <span>College name</span>
          <input required minLength={3} maxLength={150} value={name} onChange={(e) => setName(e.target.value)} className={`${inputClass} w-full`} />
        </label>
        {([['Primary colour', primary, setPrimary], ['Accent colour', accent, setAccent]] as const).map(([label, value, setter]) => (
          <label key={label} className="text-[11px] text-[#6A6158] space-y-1">
            <span className="flex items-center gap-1">
              <Palette className="w-3 h-3" /> {label}
            </span>
            <span className="flex gap-2">
              <input type="color" value={HEX.test(value) ? value : '#000000'} onChange={(e) => setter(e.target.value.toUpperCase())} className="w-10 h-9 rounded border border-[#CFC4B2]" aria-label={`${label} picker`} />
              <input value={value} onChange={(e) => setter(e.target.value)} pattern="#[0-9A-Fa-f]{6}" className={`${inputClass} flex-1 font-mono`} aria-label={label} />
            </span>
          </label>
        ))}
        <div className="flex items-end">
          <Button type="submit" variant="primary" busy={busy === 'save'} className="w-full justify-center">
            Save branding
          </Button>
        </div>
      </form>

      <div className="flex flex-wrap items-center gap-2">
        <label className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-[#F3EFE7] border border-[#CFC4B2] cursor-pointer hover:border-[#F05A28]">
          <Image className="w-3.5 h-3.5" /> {busy === 'logo' ? 'Uploading...' : branding.logoUrl ? 'Replace logo' : 'Upload logo'}
          <input
            type="file"
            accept=".png,.jpg,.jpeg,image/png,image/jpeg"
            className="hidden"
            disabled={busy !== ''}
            onChange={(e) => {
              const file = e.target.files?.[0];
              e.target.value = '';
              if (!file) return;
              if (file.size > 1024 * 1024) {
                setError('Logo must be 1 MB or smaller.');
                return;
              }
              const form = new FormData();
              form.append('logo', file);
              run('logo', () => apiRequest(`/api/colleges/${collegeId}/branding/logo`, { method: 'POST', body: form }), 'Logo updated.');
            }}
          />
        </label>
        {branding.logoUrl && (
          <Button variant="danger" busy={busy === 'remove'} onClick={() => run('remove', () => apiRequest(`/api/colleges/${collegeId}/branding/logo`, { method: 'DELETE' }), 'Logo removed.')}>
            <Trash2 className="w-3.5 h-3.5" /> Remove logo
          </Button>
        )}
        <span className="text-[11px] text-[#6A6158]">PNG or JPEG, up to 1 MB. Last change: {formatTime(branding.updatedAt)}</span>
      </div>
    </div>
  );
};

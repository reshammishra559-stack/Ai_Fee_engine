const API = 'http://localhost:5001';

const toast = (msg, type='info') => {
  const el = document.getElementById('toast') || (() => {
    const d = document.createElement('div'); d.id='toast'; document.body.appendChild(d); return d; })();
  const t = document.createElement('div'); t.className='toast-msg';
  const colors = {success:'#10b981',danger:'#ef4444',warning:'#f59e0b',info:'#3b82f6'};
  t.style.borderLeft = `4px solid ${colors[type]||colors.info}`;
  t.textContent = msg; el.appendChild(t);
  setTimeout(() => t.remove(), 3500);
};

const fmt = (n) => '₹' + parseFloat(n||0).toLocaleString('en-IN', {minimumFractionDigits:0, maximumFractionDigits:0});

const api = async (path, opts={}) => {
  try {
    const r = await fetch(API+path, {headers:{'Content-Type':'application/json'},...opts});
    return await r.json();
  } catch(e) { console.error(e); toast('API Error: '+e.message,'danger'); return null; }
};

const statusBadge = (s) => {
  const map = {'Fully Paid':'success','Half Paid':'warning','Overdue':'danger','Pending':'warning','Paid':'success'};
  return `<span class="badge badge-${map[s]||'muted'}">${s}</span>`;
};

const formatDate = (d) => d ? new Date(d).toLocaleDateString('en-IN',{day:'2-digit',month:'short',year:'numeric'}) : '—';

const showModal = (id) => document.getElementById(id)?.classList.add('open');
const hideModal = (id) => document.getElementById(id)?.classList.remove('open');

const logout = (role='student') => {
  localStorage.clear();
  window.location.href = role==='admin' ? '../../index.html' : '../../index.html';
};

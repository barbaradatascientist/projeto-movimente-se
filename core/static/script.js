/* Movimente-se — frontend (núcleo).
 * Fala com a API REST do Django (mesma origem, sessão por cookie).
 * Outros arquivos: communities.js (comunidades, feed, desafios), chat.js (conversas e chat das atividades)
 * e social.js (amigos, convites, notificações). */

const API = '/api';

/* ---------- Utilidades ---------- */
function getCookie(name) {
    const m = document.cookie.match('(^|;)\\s*' + name + '=([^;]+)');
    return m ? decodeURIComponent(m[2]) : '';
}

// Chamada à API. `body` pode ser objeto (JSON) ou FormData (upload). Devolve {ok, status, data}.
async function api(path, { method = 'GET', body } = {}) {
    const headers = { 'Accept': 'application/json' };
    const isForm = body instanceof FormData;
    if (body !== undefined && !isForm) headers['Content-Type'] = 'application/json';
    if (method !== 'GET') headers['X-CSRFToken'] = getCookie('csrftoken');
    try {
        const res = await fetch(API + path, {
            method, headers, credentials: 'same-origin',
            body: body === undefined ? undefined : (isForm ? body : JSON.stringify(body)),
        });
        const data = res.status === 204 ? null : await res.json().catch(() => null);
        return { ok: res.ok, status: res.status, data };
    } catch (e) {
        return { ok: false, status: 0, data: { detail: 'Não foi possível falar com o servidor.' } };
    }
}

// Transforma a resposta de erro do DRF em texto legível.
function errorText(data) {
    if (!data) return 'Erro inesperado.';
    if (typeof data === 'string') return data;
    if (data.detail) return data.detail;
    return Object.values(data).map(v => (Array.isArray(v) ? v : [v]).join(' ')).join('\n');
}

// Cria elementos sem innerHTML (evita XSS com dados de usuários).
function el(tag, props = {}, ...children) {
    const node = document.createElement(tag);
    Object.entries(props).forEach(([k, v]) => {
        if (v === undefined || v === null || v === false) return;
        if (k === 'class') node.className = v;
        else if (k === 'style') node.style.cssText = v;
        else if (k.startsWith('on')) node.addEventListener(k.slice(2), v);
        else node.setAttribute(k, v);
    });
    children.flat().forEach(c => { if (c !== null && c !== undefined && c !== false) node.append(c); });
    return node;
}

const DIFFICULTY = { facil: 'Fácil', moderada: 'Moderada', dificil: 'Difícil' };
const ROLE_LABEL = { leader: 'Líder', moderator: 'Moderador', member: 'Membro' };

function formatDate(iso) {
    return new Date(iso).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' });
}

function setError(id, msg) { document.getElementById(id).textContent = msg || ''; }

// Mensagem rápida de sucesso/erro (canto da tela).
let toastTimer = null;
function toast(msg, isError = false) {
    const t = document.getElementById('toast');
    t.textContent = msg;
    t.className = 'show' + (isError ? ' error' : '');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { t.className = ''; }, 3500);
}

// Foto de perfil redonda; sem foto, mostra a inicial do nome.
function avatarEl(user, size = 'md') {
    const box = el('div', { class: `avatar avatar-${size}` });
    if (user && user.avatar_url) box.append(el('img', { src: user.avatar_url, alt: user.name || '' }));
    else box.append((user && user.name ? user.name.trim()[0] : '?').toUpperCase());
    return box;
}

function roleTag(role) {
    if (role === 'leader') return el('span', { class: 'badge badge-leader' }, 'Líder');
    if (role === 'moderator') return el('span', { class: 'badge badge-mod' }, 'Moderador');
    return null;
}

function fillList(id, nodes, emptyMsg) {
    const box = document.getElementById(id);
    box.replaceChildren(...(nodes.length ? nodes : [el('p', { class: 'empty-state' }, emptyMsg)]));
}

function openModal(id) { document.getElementById(id).classList.add('active'); }

/* ---------- Estado ---------- */
let currentUser = null;
let currentTrail = null;     // atividade aberta no modal de detalhes
let editingTrailId = null;   // quando preenchido, o formulário de atividade edita em vez de criar

/* ---------- Navegação ---------- */
window.navigate = function (pageId, themeStr = null) {
    document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
    document.getElementById(`page-${pageId}`).classList.add('active');
    if (themeStr) document.body.setAttribute('data-theme', themeStr);
    window.scrollTo({ top: 0, behavior: 'smooth' });
    if (pageId !== 'chat-room' && window.stopChatPolling) window.stopChatPolling();
    if (pageId === 'home') loadTrails();
    if (pageId === 'subscribed') loadSubscribed();
    if (pageId === 'community' && window.loadCommunities) loadCommunities(true);
    if (pageId === 'chat' && window.loadConversations) loadConversations();
    if (pageId === 'profile' && window.loadProfileFriends) loadProfileFriends();
};

window.navigateSubPage = window.navigate;

window.showAuth = function () {
    document.getElementById('page-welcome').classList.remove('active');
    document.getElementById('page-auth').classList.add('active');
};

window.switchAuthTab = function (tab) {
    const tabs = document.querySelectorAll('.auth-tab');
    document.querySelectorAll('.auth-form').forEach(f => f.classList.remove('active'));
    tabs.forEach(t => t.classList.remove('active'));
    const isLogin = tab === 'login';
    tabs[isLogin ? 0 : 1].classList.add('active');
    document.getElementById(isLogin ? 'form-login' : 'form-register').classList.add('active');
};

window.closeModal = id => document.getElementById(id).classList.remove('active');

/* ---------- Autenticação e perfil ---------- */
function renderProfile() {
    const u = currentUser;
    document.getElementById('profile-name').textContent = u.name;
    document.getElementById('profile-email').textContent = u.email;
    document.getElementById('profile-avatar').replaceWith(
        Object.assign(avatarEl(u, 'xl'), { id: 'profile-avatar' }));
    document.getElementById('avatar-remove').style.display = u.avatar_url ? 'inline' : 'none';
}

function enterApp(user) {
    currentUser = user;
    renderProfile();
    document.body.classList.remove('is-guest');
    document.getElementById('page-welcome').classList.remove('active');
    document.getElementById('page-auth').classList.remove('active');
    document.getElementById('main-nav').style.display = 'flex';
    document.querySelectorAll('.nav-item').forEach(n => n.classList.toggle('active', n.dataset.target === 'home'));
    navigate('home', 'home');
    loadFilterOptions();
    if (window.startNotifications) startNotifications();
}

window.submitLogin = async function (e) {
    e.preventDefault();
    setError('login-error', '');
    const r = await api('/auth/login', {
        method: 'POST',
        body: {
            email: document.getElementById('login-email').value,
            password: document.getElementById('login-password').value,
        },
    });
    if (r.ok) enterApp(r.data); else setError('login-error', errorText(r.data));
    return false;
};

window.submitRegister = async function (e) {
    e.preventDefault();
    setError('register-error', '');
    const r = await api('/auth/register', {
        method: 'POST',
        body: {
            name: document.getElementById('register-name').value,
            email: document.getElementById('register-email').value,
            password: document.getElementById('register-password').value,
        },
    });
    if (r.ok) enterApp(r.data); else setError('register-error', errorText(r.data));
    return false;
};

window.logout = async function () {
    await api('/auth/logout', { method: 'POST' });
    currentUser = null;
    if (window.stopChatPolling) window.stopChatPolling();
    if (window.stopNotifications) window.stopNotifications();
    document.getElementById('main-nav').style.display = 'none';
    document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
    document.getElementById('page-welcome').classList.add('active');
    document.body.classList.add('is-guest');
    document.body.setAttribute('data-theme', 'home');
};

async function uploadAvatar(file) {
    setError('avatar-error', '');
    const form = new FormData();
    form.append('avatar', file);
    const r = await api('/auth/avatar', { method: 'POST', body: form });
    if (!r.ok) return setError('avatar-error', errorText(r.data));
    currentUser = r.data;
    renderProfile();
    toast('Foto de perfil atualizada.');
}

async function removeAvatar() {
    const r = await api('/auth/avatar', { method: 'DELETE' });
    if (!r.ok) return setError('avatar-error', errorText(r.data));
    currentUser.avatar_url = null;
    renderProfile();
    toast('Foto removida.');
}

/* ---------- Cards de atividade ---------- */
const STATUS_TRAIL = { cancelada: 'Cancelada', realizada: 'Realizada' };

function trailTags(trail) {
    const tags = [];
    if (trail.activity_label) tags.push(el('span', { class: 'badge badge-type' }, trail.activity_label));
    if (STATUS_TRAIL[trail.status]) tags.push(el('span', { class: 'badge status-' + trail.status }, STATUS_TRAIL[trail.status]));
    if (trail.visibility === 'comunidade') {
        tags.push(el('span', { class: 'badge badge-exclusive' }, `🔒 Exclusiva · ${trail.community_name}`));
    } else if (trail.organizer_in_community) {
        tags.push(el('span', { class: 'badge badge-community' }, '👥 Organizador de comunidade'));
    }
    return tags;
}

function trailCard(trail, extra) {
    const vagas = trail.spots_left === 0 ? 'Sem vagas' : `${trail.spots_left} vaga(s)`;
    const tags = trailTags(trail);
    return el('div', { class: 'activity-card', onclick: () => openDetails(trail.id) },
        el('div', { class: 'card-content' },
            el('div', { class: 'tag-row' }, extra || null, tags),
            el('h3', { class: 'card-title' }, trail.name),
            el('div', { class: 'card-meta' },
                el('span', {}, `📍 ${trail.city}, ${trail.state}`),
                el('span', {}, trail.distance_km ? `🥾 ${Number(trail.distance_km)} km` : '')),
            el('div', { class: 'card-meta' },
                el('span', {}, formatDate(trail.starts_at)),
                el('span', {}, `${DIFFICULTY[trail.difficulty]} · ${vagas}`)),
            el('div', { class: 'guide-info' },
                avatarEl(trail.created_by, 'sm'),
                el('span', { style: 'font-size:0.9rem;font-weight:500;' }, trail.created_by.name))));
}

/* ---------- Explorar ---------- */
let searchTimer = null;
let filterOptions = { states: [], cities: [], activity_types: [] };

const filterEls = () => ({
    state: document.getElementById('filter-state'),
    city: document.getElementById('filter-city'),
    type: document.getElementById('filter-type'),
});

// Preenche os filtros com o que existe de verdade no banco (estados/cidades das atividades visíveis).
async function loadFilterOptions() {
    const r = await api('/trails/filter-options');
    if (!r.ok) return;
    filterOptions = r.data;
    const f = filterEls();
    const keep = { state: f.state.value, city: f.city.value, type: f.type.value };
    f.state.replaceChildren(el('option', { value: '' }, 'Todos os estados'),
        ...filterOptions.states.map(u => el('option', { value: u }, u)));
    f.type.replaceChildren(el('option', { value: '' }, 'Todos os tipos'),
        ...filterOptions.activity_types.map(t => el('option', { value: t.slug }, t.name)));
    f.state.value = keep.state; f.type.value = keep.type;
    fillCityOptions(keep.city);
}

// As cidades listadas dependem do estado escolhido.
function fillCityOptions(selected = '') {
    const f = filterEls();
    const cities = [...new Set(filterOptions.cities
        .filter(c => !f.state.value || c.state === f.state.value).map(c => c.city))].sort((a, b) => a.localeCompare(b, 'pt-BR'));
    f.city.replaceChildren(el('option', { value: '' }, 'Todas as cidades'),
        ...cities.map(c => el('option', { value: c }, c)));
    f.city.value = cities.includes(selected) ? selected : '';
}

function activeFilterQuery() {
    const f = filterEls();
    const params = new URLSearchParams();
    if (f.state.value) params.set('state', f.state.value);
    if (f.city.value) params.set('city', f.city.value);
    if (f.type.value) params.set('activity_type', f.type.value);
    return params;
}

async function loadTrails() {
    const q = document.getElementById('search-input').value.trim();
    const params = activeFilterQuery();   // filtros combinam entre si e com a busca por texto
    if (q) params.set('search', q);
    const r = await api('/trails?' + params);
    if (!r.ok) return fillList('trail-list', [], errorText(r.data));
    let results = r.data.results;
    if (q && !results.length) {
        // Se o texto não achou por nome/descrição, tenta como localização (cidade, UF, ponto de encontro).
        params.delete('search');
        params.set('location', q);
        const loc = await api('/trails?' + params);
        if (loc.ok) results = loc.data.results;
    }
    const filtering = [...activeFilterQuery().keys()].length > 0 || q;
    fillList('trail-list', results.map(t => trailCard(t)),
        filtering ? 'Nenhuma atividade encontrada com estes filtros.' : 'Nenhuma atividade publicada ainda.');
}

/* ---------- Detalhes / inscrição ---------- */
window.openDetails = async function (id) {
    setError('detail-error', '');
    const r = await api(`/trails/${id}`);
    if (!r.ok) { toast(errorText(r.data), true); return; }
    const t = currentTrail = r.data;
    document.getElementById('detail-title').textContent = t.name;
    document.getElementById('detail-guide').textContent = ' ' + t.created_by.name;
    document.getElementById('detail-guide-avatar').replaceChildren(avatarEl(t.created_by, 'sm'));
    document.getElementById('detail-tags').replaceChildren(...trailTags(t));
    const statusBox = document.getElementById('detail-status');
    statusBox.style.display = t.status === 'ativa' ? 'none' : 'block';
    statusBox.textContent = t.status === 'cancelada' ? 'Esta atividade foi cancelada pelo organizador.'
        : (t.status === 'realizada' ? 'Esta atividade foi marcada como realizada.' : '');
    document.getElementById('detail-desc').textContent = t.description || 'Sem descrição.';
    document.getElementById('detail-meta').textContent =
        `${formatDate(t.starts_at)} · ${t.city}/${t.state}` +
        (t.meeting_point ? ` · ${t.meeting_point}` : '') +
        ` · ${DIFFICULTY[t.difficulty]} · ${t.enrolled_count}/${t.max_participants} inscritos`;

    const box = document.getElementById('detail-participants');
    box.replaceChildren();
    if (t.is_guide) {
        box.append(el('strong', {}, `Inscritos (${t.participants.length})`),
            t.participants.length
                ? el('ul', { class: 'plain-list' }, t.participants.map(p =>
                    el('li', {}, avatarEl(p, 'sm'), el('span', {}, p.name))))
                : el('p', {}, 'Ninguém se inscreveu ainda.'));
    }

    const action = document.getElementById('detail-action');
    const active = t.status === 'ativa';
    // '' devolve o display da folha de estilo (grade de ações do criador); 'none' esconde para terceiros.
    document.getElementById('detail-owner').style.display = t.is_guide ? '' : 'none';
    document.getElementById('detail-edit').style.display = t.is_guide && active ? '' : 'none';
    document.getElementById('detail-complete').style.display = t.is_guide && active ? '' : 'none';
    document.getElementById('detail-cancel').style.display = t.is_guide && active ? '' : 'none';
    if (t.is_guide || (!active && !t.is_enrolled)) {
        action.style.display = 'none';
    } else {
        action.style.display = 'block';
        action.disabled = !t.is_enrolled && (t.spots_left === 0 || !active);
        action.textContent = t.is_enrolled ? 'Cancelar inscrição'
            : (action.disabled ? 'Sem vagas' : 'Participar (Inscrever-se)');
        action.onclick = () => toggleEnrollment(t);
    }
    const chatBtn = document.getElementById('detail-chat');
    chatBtn.style.display = t.can_chat ? '' : 'none';
    chatBtn.onclick = () => { closeModal('modal-details'); openActivityChat(t.id); };
    const inviteBtn = document.getElementById('detail-invite');
    inviteBtn.style.display = active ? '' : 'none';
    // sem botões visíveis, o grupo some para não deixar um vão extra
    document.getElementById('detail-extra').style.display = (t.can_chat || active) ? '' : 'none';
    inviteBtn.onclick = () => openInviteModal(t);
    openModal('modal-details');
};

async function toggleEnrollment(t) {
    setError('detail-error', '');
    const r = await api(`/trails/${t.id}/enroll`, { method: t.is_enrolled ? 'DELETE' : 'POST' });
    if (!r.ok) return setError('detail-error', errorText(r.data));
    toast(t.is_enrolled ? 'Inscrição cancelada.' : 'Inscrição confirmada!');
    await openDetails(t.id);
    loadTrails();
    loadSubscribed();
}

async function deleteTrail(id) {
    if (!confirm('Excluir esta atividade? Esta ação não pode ser desfeita.')) return;
    const r = await api(`/trails/${id}`, { method: 'DELETE' });
    if (!r.ok) return setError('detail-error', errorText(r.data));
    closeModal('modal-details');
    toast('Atividade excluída.');
    loadTrails();
    loadGuideList();
}

async function changeTrailStatus(action) {
    const text = action === 'complete'
        ? 'Marcar como realizada? O chat da atividade será encerrado (o histórico continua disponível).'
        : 'Cancelar esta atividade? Os inscritos serão avisados pelo status e o chat será encerrado.';
    if (!confirm(text)) return;
    const r = await api(`/trails/${currentTrail.id}/${action}`, { method: 'POST' });
    if (!r.ok) return setError('detail-error', errorText(r.data));
    toast(action === 'complete' ? 'Atividade marcada como realizada.' : 'Atividade cancelada.');
    await openDetails(currentTrail.id);
    loadTrails(); loadGuideList(); loadFilterOptions();
}

/* ---------- Inscritos / Histórico ---------- */
async function loadSubscribed() {
    const r = await api('/me/enrollments');
    if (!r.ok) return;
    const now = Date.now();
    const upcoming = r.data.results.filter(e => e.status === 'ativa' && e.trail.status === 'ativa'
        && new Date(e.trail.starts_at) > now);
    fillList('subscribed-list', upcoming.map(e => {
        const card = trailCard(e.trail);
        card.querySelector('.card-content').append(el('button', {
            class: 'btn btn-outline btn-danger', type: 'button', style: 'margin-top:15px;',
            onclick: async ev => {
                ev.stopPropagation();
                const res = await api(`/trails/${e.trail.id}/enroll`, { method: 'DELETE' });
                toast(res.ok ? 'Inscrição cancelada.' : errorText(res.data), !res.ok);
                loadSubscribed();
            },
        }, 'Cancelar'));
        return card;
    }), 'Você ainda não se inscreveu em nenhuma atividade.');
}

window.openHistory = async function () {
    navigate('history');
    const r = await api('/me/enrollments');
    if (!r.ok) return;
    const now = Date.now();
    const past = r.data.results.filter(e => e.status === 'cancelada' || e.trail.status !== 'ativa'
        || new Date(e.trail.starts_at) <= now);
    fillList('history-list', past.map(e =>
        trailCard(e.trail, el('span', { class: 'badge' },
            e.status === 'cancelada' ? 'Inscrição cancelada' : (STATUS_TRAIL[e.trail.status] || 'Realizada')))),
        'Nenhuma atividade no histórico.');
};

/* ---------- Painel do guia ---------- */
async function loadGuideList() {
    const r = await api('/me/trails');
    if (!r.ok) return;
    fillList('guide-list', r.data.results.map(t => trailCard(t)),
        'Você ainda não publicou nenhuma atividade.');
}

window.openGuideDash = function () { navigate('guide-dash'); loadGuideList(); };

/* ---------- Criar / editar atividade ---------- */
function toLocalInput(iso) {
    const d = new Date(iso);
    const pad = n => String(n).padStart(2, '0');
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

let activityTypes = [];

async function fillActivityTypes(selectedSlug) {
    if (!activityTypes.length) {
        const r = await api('/activity-types');
        activityTypes = r.ok ? r.data : [];
    }
    const select = document.getElementById('ev-type');
    select.replaceChildren(el('option', { value: '' }, 'Selecione...'),
        ...activityTypes.map(t => el('option', { value: t.slug }, t.name)));
    select.value = selectedSlug || '';
}

function syncTypeFields() {
    const t = activityTypes.find(x => x.slug === document.getElementById('ev-type').value);
    document.getElementById('ev-custom-group').style.display = t && t.is_other ? 'block' : 'none';
    document.getElementById('ev-custom').required = !!(t && t.is_other);
}

async function fillCommunityChoices(selectedId) {
    const select = document.getElementById('ev-community');
    const hint = document.getElementById('ev-community-hint');
    const r = await api('/communities?mine=true');
    const mine = r.ok ? r.data.results : [];
    select.replaceChildren(...mine.map(c => el('option', { value: c.id }, c.name)));
    if (selectedId) select.value = selectedId;
    hint.textContent = mine.length ? '' : 'Você ainda não participa de nenhuma comunidade. Crie ou entre em uma na aba Comunidades.';
}

function syncVisibilityFields() {
    const exclusive = document.getElementById('ev-visibility').value === 'comunidade';
    document.getElementById('ev-community-group').style.display = exclusive ? 'block' : 'none';
}

window.openCreateModal = async function (trail = null) {
    setError('create-error', '');
    editingTrailId = trail ? trail.id : null;
    const val = (id, v) => { document.getElementById(id).value = v ?? ''; };
    document.getElementById('ev-heading').textContent = trail ? 'Editar atividade' : 'Publicar Exercício';
    document.getElementById('ev-submit').textContent = trail ? 'Salvar alterações' : 'Publicar';
    val('ev-name', trail && trail.name); val('ev-desc', trail && trail.description);
    val('ev-visibility', trail ? trail.visibility : 'publica');
    val('ev-difficulty', trail ? trail.difficulty : 'facil');
    await fillActivityTypes(trail && trail.activity_type);
    val('ev-custom', trail && trail.custom_type_name);
    syncTypeFields();
    val('ev-city', trail && trail.city); val('ev-state', trail && trail.state);
    val('ev-meeting', trail && trail.meeting_point);
    val('ev-distance', trail && trail.distance_km ? Number(trail.distance_km) : '');
    val('ev-starts', trail ? toLocalInput(trail.starts_at) : '');
    val('ev-max', trail ? trail.max_participants : 10);
    await fillCommunityChoices(trail && trail.community);
    syncVisibilityFields();
    openModal('modal-create-event');
};

window.submitCreate = async function (e) {
    e.preventDefault();
    setError('create-error', '');
    const val = id => document.getElementById(id).value;
    const exclusive = val('ev-visibility') === 'comunidade';
    const body = {
        name: val('ev-name'), description: val('ev-desc'), difficulty: val('ev-difficulty'),
        activity_type: val('ev-type'), custom_type_name: val('ev-custom'),
        city: val('ev-city'), state: val('ev-state'), meeting_point: val('ev-meeting'),
        starts_at: new Date(val('ev-starts')).toISOString(),
        max_participants: Number(val('ev-max')),
        visibility: val('ev-visibility'),
        community: exclusive ? Number(val('ev-community')) || null : null,
        distance_km: val('ev-distance') || null,
    };
    const editing = editingTrailId !== null;
    const r = await api(editing ? `/trails/${editingTrailId}` : '/trails',
        { method: editing ? 'PATCH' : 'POST', body });
    if (!r.ok) { setError('create-error', errorText(r.data)); return false; }
    e.target.reset();
    closeModal('modal-create-event');
    closeModal('modal-details');
    toast(editing ? 'Atividade atualizada.' : 'Atividade publicada!');
    loadTrails();
    loadFilterOptions();
    loadGuideList();
    return false;
};

/* ---------- Inicialização ---------- */
document.addEventListener('DOMContentLoaded', async () => {
    document.querySelectorAll('.nav-item').forEach(item => {
        item.addEventListener('click', ev => {
            ev.preventDefault();
            document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
            item.classList.add('active');
            navigate(item.dataset.target, item.dataset.theme);
        });
    });

    document.getElementById('search-toggle').addEventListener('click', () => {
        const bar = document.getElementById('search-bar');
        bar.style.display = bar.style.display === 'none' ? 'block' : 'none';
        if (bar.style.display === 'block') document.getElementById('search-input').focus();
    });
    document.getElementById('search-input').addEventListener('input', () => {
        clearTimeout(searchTimer);
        searchTimer = setTimeout(loadTrails, 300);
    });

    document.getElementById('ev-visibility').addEventListener('change', syncVisibilityFields);
    document.getElementById('ev-type').addEventListener('change', syncTypeFields);
    document.getElementById('filter-state').addEventListener('change', () => { fillCityOptions(); loadTrails(); });
    document.getElementById('filter-city').addEventListener('change', loadTrails);
    document.getElementById('filter-type').addEventListener('change', loadTrails);
    document.getElementById('filter-clear').addEventListener('click', () => {
        const f = filterEls();
        f.state.value = ''; f.type.value = '';
        document.getElementById('search-input').value = '';
        fillCityOptions();
        loadTrails();
    });
    document.getElementById('detail-complete').addEventListener('click', () => changeTrailStatus('complete'));
    document.getElementById('detail-cancel').addEventListener('click', () => changeTrailStatus('cancel'));
    document.getElementById('detail-edit').addEventListener('click', () => openCreateModal(currentTrail));
    document.getElementById('detail-delete').addEventListener('click', () => deleteTrail(currentTrail.id));

    document.getElementById('avatar-input').addEventListener('change', ev => {
        const file = ev.target.files[0];
        ev.target.value = '';
        if (file) uploadAvatar(file);
    });
    document.getElementById('avatar-remove').addEventListener('click', removeAvatar);

    // Retoma a sessão se o usuário já estiver logado (cookie de sessão).
    const me = await api('/auth/me');
    if (me.ok) enterApp(me.data);
});

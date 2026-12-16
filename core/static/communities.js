/* Comunidades: lista, feed (fotos, curtidas, comentários), desafios e integrantes.
 * Depende das utilidades de script.js (api, el, toast, avatarEl...). */

let communityTab = 'mine';          // 'mine' | 'discover'
let communityPage = 1;
let searchCommTimer = null;
let currentCommunity = null;        // comunidade aberta
let currentSection = 'feed';
let postPage = 1;
let editingCommunityId = null;
let editingChallengeId = null;
let openChallengeId = null;
let suggestingChallenge = false;   // o modal de desafio está sendo usado para SUGERIR (membro comum)
let composerChallenge = null;      // desafio pré-identificado no formulário de publicação
let composerTagged = new Set();    // ids de amigos marcados
let taggableFriends = [];

const canManageChallenges = () => currentCommunity && ['leader', 'moderator'].includes(currentCommunity.my_role);
const isLeader = () => currentCommunity && currentCommunity.my_role === 'leader';

/* ---------- Lista de comunidades ---------- */
window.setCommunityTab = function (tab) {
    communityTab = tab;
    document.getElementById('seg-mine').classList.toggle('active', tab === 'mine');
    document.getElementById('seg-discover').classList.toggle('active', tab === 'discover');
    loadCommunities(true);
};

function communityCard(c) {
    const cover = el('div', { class: 'cover' });
    if (c.cover_url) cover.style.backgroundImage = `url("${c.cover_url}")`;
    return el('div', { class: 'activity-card community-card', onclick: () => openCommunity(c.id) },
        cover,
        el('div', { class: 'card-content' },
            el('div', { class: 'tag-row' }, roleTag(c.my_role),
                c.my_role === 'member' ? el('span', { class: 'badge' }, 'Membro') : null),
            el('h3', { class: 'card-title' }, c.name),
            el('p', { class: 'clamp' }, c.description || 'Sem descrição.'),
            el('div', { class: 'card-meta' },
                el('span', {}, `👥 ${c.member_count} membro(s)`),
                el('span', {}, `Líder: ${c.leader.name}`)),
            c.my_role ? null : el('button', {
                class: 'btn btn-primary btn-sm', type: 'button',
                onclick: ev => { ev.stopPropagation(); joinCommunity(c.id); },
            }, 'Entrar na comunidade')));
}

window.loadCommunities = async function (reset = false) {
    if (reset) communityPage = 1;
    const q = document.getElementById('community-search').value.trim();
    const params = new URLSearchParams({ page: communityPage });
    if (communityTab === 'mine') params.set('mine', 'true');
    if (q) params.set('search', q);
    const r = await api('/communities?' + params);
    const list = document.getElementById('community-list');
    if (!r.ok) return fillList('community-list', [], errorText(r.data));
    const cards = r.data.results.map(communityCard);
    if (reset) {
        fillList('community-list', cards, communityTab === 'mine'
            ? 'Você ainda não participa de nenhuma comunidade. Veja a aba "Descobrir" ou crie a sua.'
            : 'Nenhuma comunidade encontrada.');
    } else {
        list.append(...cards);
    }
    document.getElementById('community-more').style.display = r.data.next ? 'block' : 'none';
};

async function joinCommunity(id) {
    const r = await api(`/communities/${id}/join`, { method: 'POST' });
    toast(r.ok ? 'Você entrou na comunidade!' : errorText(r.data), !r.ok);
    if (r.ok) {
        if (currentCommunity && currentCommunity.id === id) openCommunity(id); else loadCommunities(true);
    }
}

/* ---------- Criar / editar comunidade ---------- */
window.openCommunityModal = function (community = null) {
    editingCommunityId = community ? community.id : null;
    setError('community-error', '');
    document.getElementById('cm-heading').textContent = community ? 'Editar comunidade' : 'Criar comunidade';
    document.getElementById('cm-name').value = community ? community.name : '';
    document.getElementById('cm-desc').value = community ? community.description : '';
    document.getElementById('cm-cover').value = '';
    openModal('modal-community');
};

window.submitCommunity = async function (e) {
    e.preventDefault();
    setError('community-error', '');
    const form = new FormData();
    form.append('name', document.getElementById('cm-name').value);
    form.append('description', document.getElementById('cm-desc').value);
    const file = document.getElementById('cm-cover').files[0];
    if (file) form.append('cover', file);
    const editing = editingCommunityId !== null;
    const r = await api(editing ? `/communities/${editingCommunityId}` : '/communities',
        { method: editing ? 'PATCH' : 'POST', body: form });
    if (!r.ok) { setError('community-error', errorText(r.data)); return false; }
    closeModal('modal-community');
    toast(editing ? 'Comunidade atualizada.' : 'Comunidade criada! Você é o líder.');
    if (editing) openCommunity(r.data.id); else { setCommunityTab('mine'); openCommunity(r.data.id); }
    return false;
};

/* ---------- Página da comunidade ---------- */
window.openCommunity = async function (id) {
    const r = await api(`/communities/${id}`);
    if (!r.ok) { toast(errorText(r.data), true); return; }
    currentCommunity = r.data;
    navigate('community-detail', 'community');
    renderCommunityHeader();
    const member = !!currentCommunity.my_role;
    document.getElementById('cd-locked').style.display = member ? 'none' : 'block';
    document.getElementById('cd-body').style.display = member ? 'block' : 'none';
    resetComposer();
    if (member) setCommunitySection('feed');
};

function renderCommunityHeader() {
    const c = currentCommunity;
    document.getElementById('cd-title-bar').textContent = c.name;
    const cover = el('div', { class: 'cover cover-lg' });
    if (c.cover_url) cover.style.backgroundImage = `url("${c.cover_url}")`;
    const actions = [];
    if (!c.my_role) {
        actions.push(el('button', { class: 'btn btn-primary btn-sm', type: 'button', onclick: () => joinCommunity(c.id) }, 'Entrar na comunidade'));
    } else if (isLeader()) {
        actions.push(
            el('button', { class: 'btn btn-outline btn-sm', type: 'button', onclick: () => openCommunityModal(c) }, 'Editar'),
            el('button', { class: 'btn btn-outline btn-sm btn-danger', type: 'button', onclick: deleteCommunity }, 'Excluir'));
    } else {
        actions.push(el('button', { class: 'btn btn-outline btn-sm btn-danger', type: 'button', onclick: leaveCommunity }, 'Sair da comunidade'));
    }
    document.getElementById('cd-header').replaceChildren(
        cover,
        el('div', { class: 'hero-info' },
            el('div', { class: 'tag-row' }, roleTag(c.my_role),
                c.my_role === 'member' ? el('span', { class: 'badge' }, 'Membro') : null),
            el('h2', {}, c.name),
            el('p', {}, c.description || 'Sem descrição.'),
            el('div', { class: 'card-meta' },
                el('span', {}, `👥 ${c.member_count} membro(s)`),
                el('span', { class: 'inline' }, 'Líder: ', c.leader.name)),
            el('div', { class: 'btn-row' }, actions)));
}

async function deleteCommunity() {
    if (!confirm('Excluir a comunidade? Publicações, desafios e atividades exclusivas dela serão apagados.')) return;
    const r = await api(`/communities/${currentCommunity.id}`, { method: 'DELETE' });
    if (!r.ok) return toast(errorText(r.data), true);
    toast('Comunidade excluída.');
    currentCommunity = null;
    navigate('community');
}

async function leaveCommunity() {
    if (!confirm('Sair desta comunidade?')) return;
    const r = await api(`/communities/${currentCommunity.id}/membership`, { method: 'DELETE' });
    if (!r.ok) return toast(errorText(r.data), true);
    toast('Você saiu da comunidade.');
    navigate('community');
}

window.setCommunitySection = function (section) {
    currentSection = section;
    document.querySelectorAll('#cd-body .segmented .seg').forEach(b =>
        b.classList.toggle('active', b.dataset.section === section));
    ['feed', 'challenges', 'members'].forEach(s =>
        document.getElementById(`cd-${s}`).style.display = s === section ? 'block' : 'none');
    if (section === 'feed') { loadPosts(true); loadTaggableFriends(); }
    if (section === 'challenges') loadChallenges();
    if (section === 'members') loadMembers();
};

/* ---------- Feed ---------- */
const postImageInput = () => document.getElementById('post-image');

function postElement(p) {
    const body = el('div', { class: 'post' });
    const comments = el('div', { class: 'comments', style: 'display:none;' });
    const likeBtn = el('button', { class: 'post-action' + (p.liked_by_me ? ' liked' : ''), type: 'button' },
        el('i', { class: 'fas fa-heart' }), el('span', {}, String(p.like_count)));
    const commentBtn = el('button', { class: 'post-action', type: 'button' },
        el('i', { class: 'fas fa-comment' }), el('span', {}, String(p.comment_count)));

    likeBtn.addEventListener('click', async () => {
        const liked = likeBtn.classList.contains('liked');
        const r = await api(`/posts/${p.id}/like`, { method: liked ? 'DELETE' : 'PUT' });
        if (!r.ok) return toast(errorText(r.data), true);
        likeBtn.classList.toggle('liked', r.data.liked);
        likeBtn.lastChild.textContent = r.data.like_count;
    });
    commentBtn.addEventListener('click', async () => {
        const open = comments.style.display === 'none';
        comments.style.display = open ? 'block' : 'none';
        if (open) await renderComments(p, comments, commentBtn);
    });

    // append() nativo escreve "null" na tela; por isso as partes ausentes são filtradas antes.
    body.append(...[
        el('div', { class: 'post-head' },
            el('div', { class: 'clickable', onclick: () => openMemberModal(p.author, p.author_role) }, avatarEl(p.author, 'md')),
            el('div', { class: 'post-who' },
                el('div', { class: 'who-name clickable', onclick: () => openMemberModal(p.author, p.author_role) },
                    p.author.name, ' ', roleTag(p.author_role)),
                el('div', { class: 'muted small' }, formatDate(p.created_at))),
            p.can_delete ? el('button', {
                class: 'icon-btn', type: 'button', title: 'Excluir publicação',
                onclick: async () => {
                    if (!confirm('Excluir esta publicação?')) return;
                    const r = await api(`/posts/${p.id}`, { method: 'DELETE' });
                    if (!r.ok) return toast(errorText(r.data), true);
                    body.remove();
                    toast('Publicação excluída.');
                },
            }, el('i', { class: 'fas fa-trash' })) : null),
        p.text ? el('p', { class: 'post-text' }, p.text) : null,
        p.challenge ? el('div', { class: 'tag-row' },
            el('span', { class: 'badge badge-challenge clickable', title: 'Ver desafio', onclick: () => openChallenge(p.challenge.id) },
                p.challenge.hashtag),
            p.challenge.value !== null ? el('span', { class: 'badge' }, `${fmtNum(p.challenge.value)} ${p.challenge.unit}`) : null) : null,
        p.tagged && p.tagged.length ? el('div', { class: 'tagged-line small' }, 'Com ',
            p.tagged.flatMap((u, i) => [i ? ', ' : '', el('span', { class: 'who-name clickable', onclick: () => openMemberModal(u) }, u.name)])) : null,
        p.image_url ? el('img', { class: 'post-img', src: p.image_url, alt: 'Foto da publicação', loading: 'lazy' }) : null,
        el('div', { class: 'post-actions' }, likeBtn, commentBtn),
        comments].filter(Boolean));
    return body;
}

async function renderComments(post, box, commentBtn) {
    const r = await api(`/posts/${post.id}/comments`);
    if (!r.ok) return box.replaceChildren(el('p', { class: 'form-error' }, errorText(r.data)));
    const list = el('div', { class: 'comment-list' });
    const addOne = c => list.append(el('div', { class: 'comment' },
        el('div', { class: 'clickable', onclick: () => openMemberModal(c.author) }, avatarEl(c.author, 'sm')),
        el('div', { class: 'comment-body' },
            el('strong', { class: 'clickable', onclick: () => openMemberModal(c.author) }, c.author.name), ' ', el('span', {}, c.text),
            c.can_delete ? el('button', {
                class: 'link-btn', type: 'button', onclick: async ev => {
                    const res = await api(`/comments/${c.id}`, { method: 'DELETE' });
                    if (!res.ok) return toast(errorText(res.data), true);
                    ev.target.closest('.comment').remove();
                    commentBtn.lastChild.textContent = String(Math.max(Number(commentBtn.lastChild.textContent) - 1, 0));
                },
            }, 'excluir') : null)));
    r.data.forEach(addOne);

    // Comentários aceitam apenas texto: o formulário não tem campo de arquivo.
    const input = el('input', { type: 'text', maxlength: '1000', placeholder: 'Escreva um comentário...' });
    const form = el('form', { class: 'comment-form' }, input, el('button', { class: 'btn btn-primary btn-sm', type: 'submit' }, 'Enviar'));
    form.addEventListener('submit', async ev => {
        ev.preventDefault();
        if (!input.value.trim()) return;
        const res = await api(`/posts/${post.id}/comments`, { method: 'POST', body: { text: input.value } });
        if (!res.ok) return toast(errorText(res.data), true);
        addOne(res.data);
        input.value = '';
        commentBtn.lastChild.textContent = String(Number(commentBtn.lastChild.textContent) + 1);
    });
    box.replaceChildren(list, form);
}

async function loadPosts(reset = false) {
    if (reset) postPage = 1;
    const r = await api(`/communities/${currentCommunity.id}/posts?page=${postPage}`);
    if (!r.ok) return toast(errorText(r.data), true);
    const box = document.getElementById('post-list');
    const items = r.data.results.map(postElement);
    if (reset) fillList('post-list', items, 'Ainda não há publicações. Seja o primeiro a compartilhar!');
    else box.append(...items);
    document.getElementById('post-more').style.display = r.data.next ? 'block' : 'none';
}

// Mostra/oculta o bloco do desafio no formulário (a hashtag é só um chip visual; o vínculo real é o id).
function renderComposerChallenge() {
    const box = document.getElementById('post-challenge-box');
    box.style.display = composerChallenge ? 'block' : 'none';
    if (!composerChallenge) return;
    document.getElementById('post-challenge-chip').textContent = composerChallenge.hashtag;
    document.getElementById('post-challenge-label').textContent =
        `Quanto você realizou? (${composerChallenge.unit})`;
    const input = document.getElementById('post-challenge-value');
    input.step = composerChallenge.metric === 'activity_count' ? '1' : '0.01';
    input.min = composerChallenge.metric === 'activity_count' ? '1' : '0.01';
}

function renderTagOptions() {
    const box = document.getElementById('post-tags-options');
    box.replaceChildren(...(taggableFriends.length ? taggableFriends.map(f => {
        const chip = el('button', { class: 'chip' + (composerTagged.has(f.id) ? ' selected' : ''), type: 'button' }, avatarEl(f, 'sm'), f.name);
        chip.addEventListener('click', () => {
            if (composerTagged.has(f.id)) composerTagged.delete(f.id); else composerTagged.add(f.id);
            chip.classList.toggle('selected');
        });
        return chip;
    }) : [el('span', { class: 'muted small' }, 'Você não tem amigos nesta comunidade para marcar.')]));
}

function resetComposer() {
    document.getElementById('post-text').value = '';
    postImageInput().value = '';
    document.getElementById('post-image-name').textContent = '';
    document.getElementById('post-challenge-value').value = '';
    document.getElementById('post-tags-box').style.display = 'none';
    composerChallenge = null;
    composerTagged = new Set();
    renderComposerChallenge();
}

// "Registrar participação": abre o formulário de publicação já ligado ao desafio.
window.startChallengePost = function (ch) {
    closeModal('modal-challenge-detail');
    composerChallenge = ch;
    setCommunitySection('feed');
    renderComposerChallenge();
    const text = document.getElementById('post-text');
    text.scrollIntoView({ behavior: 'smooth', block: 'center' });
    text.focus();
};

window.submitPost = async function (e) {
    e.preventDefault();
    setError('post-error', '');
    const text = document.getElementById('post-text').value;
    const file = postImageInput().files[0];
    const value = document.getElementById('post-challenge-value').value;
    if (composerChallenge && !value) { setError('post-error', 'Informe o valor realizado no desafio.'); return false; }
    if (!composerChallenge && !text.trim() && !file) { setError('post-error', 'Escreva um texto ou escolha uma foto.'); return false; }
    const form = new FormData();
    form.append('text', text);
    if (file) form.append('image', file);
    composerTagged.forEach(id => form.append('tagged', id));
    if (composerChallenge) {
        form.append('challenge', composerChallenge.id);
        form.append('challenge_value', value);
    }
    const r = await api(`/communities/${currentCommunity.id}/posts`, { method: 'POST', body: form });
    if (!r.ok) { setError('post-error', errorText(r.data)); return false; }
    const joined = !!composerChallenge;
    resetComposer();
    toast(joined ? 'Publicado! Sua participação no desafio foi registrada.' : 'Publicado!');
    loadPosts(true);
    return false;
};

async function loadTaggableFriends() {
    const r = await api(`/communities/${currentCommunity.id}/taggable-friends`);
    taggableFriends = r.ok ? r.data : [];
    renderTagOptions();
}

/* ---------- Desafios ---------- */
function progressBar(percent) {
    return el('div', { class: 'progress' }, el('div', { class: 'progress-fill', style: `width:${percent}%` }));
}

const STATUS_LABEL = { agendado: 'Agendado', em_andamento: 'Em andamento', encerrado: 'Encerrado' };
const fmtNum = v => Number(v).toLocaleString('pt-BR', { maximumFractionDigits: 2 });
const fmtDay = d => new Date(d + 'T00:00:00').toLocaleDateString('pt-BR');

const SUGGESTION_LABEL = { pendente: 'Pendente', aprovada: 'Aprovada', recusada: 'Recusada' };

// Líder: sugestões pendentes para decidir. Demais membros: acompanham o status das próprias sugestões.
async function loadSuggestions() {
    const box = document.getElementById('suggestion-box');
    const r = await api(`/communities/${currentCommunity.id}/challenge-suggestions`);
    if (!r.ok) return box.replaceChildren();
    const leader = isLeader();
    const list = leader ? r.data.filter(x => x.status === 'pendente') : r.data;
    if (!list.length) return box.replaceChildren();
    box.replaceChildren(el('h4', { class: 'section-title' }, leader ? 'Sugestões aguardando sua decisão' : 'Minhas sugestões'),
        ...list.map(sg => el('div', { class: 'suggestion' },
            el('div', { class: 'tag-row' }, el('span', { class: 'badge status-' + sg.status }, SUGGESTION_LABEL[sg.status])),
            el('strong', {}, sg.name),
            el('div', { class: 'muted small' },
                `Meta: ${fmtNum(sg.goal)} ${sg.unit} · ${fmtDay(sg.starts_on)} – ${fmtDay(sg.ends_on)}` +
                (leader ? ` · sugerido por ${sg.suggested_by.name}` : '')),
            sg.description ? el('p', { class: 'small' }, sg.description) : null,
            sg.status === 'recusada' && sg.reject_reason ? el('p', { class: 'small muted' }, `Motivo da recusa: ${sg.reject_reason}`) : null,
            leader && sg.status === 'pendente' ? el('div', { class: 'btn-row' },
                el('button', { class: 'btn btn-primary btn-sm', type: 'button', onclick: () => reviewSuggestion(sg, 'approve') }, 'Aprovar'),
                el('button', { class: 'btn btn-outline btn-sm btn-danger', type: 'button', onclick: () => openRejectModal(sg) }, 'Recusar')) : null)));
}

async function reviewSuggestion(sg, action, reason = '') {
    const r = await api(`/challenge-suggestions/${sg.id}/${action}`, { method: 'POST', body: { reason } });
    if (!r.ok) return { error: errorText(r.data) };
    toast(action === 'approve' ? 'Sugestão aprovada: o desafio já está disponível.' : 'Sugestão recusada.');
    loadChallenges();
    return {};
}

let rejectingSuggestion = null;
function openRejectModal(sg) {
    rejectingSuggestion = sg;
    document.getElementById('reject-reason').value = '';
    setError('reject-error', '');
    openModal('modal-reject');
}

async function loadChallenges() {
    const manage = canManageChallenges();
    document.getElementById('challenge-new').style.display = manage ? 'inline-block' : 'none';
    // Líder/moderador criam direto; membros comuns sugerem ao líder.
    document.getElementById('challenge-suggest').style.display = currentCommunity.my_role === 'member' ? 'inline-block' : 'none';
    loadSuggestions();
    const r = await api(`/communities/${currentCommunity.id}/challenges`);
    if (!r.ok) return toast(errorText(r.data), true);
    fillList('challenge-list', r.data.map(ch =>
        el('div', { class: 'activity-card', onclick: () => openChallenge(ch.id) },
            el('div', { class: 'card-content' },
                el('div', { class: 'tag-row' }, el('span', { class: 'badge status-' + ch.status }, STATUS_LABEL[ch.status]),
                    ch.is_participant ? el('span', { class: 'badge' }, 'Participando') : null),
                el('h3', { class: 'card-title' }, ch.name),
                el('div', { class: 'card-meta' },
                    el('span', {}, `Meta: ${fmtNum(ch.goal)} ${ch.unit}`),
                    el('span', {}, `${fmtDay(ch.starts_on)} – ${fmtDay(ch.ends_on)}`)),
                ch.is_participant ? [progressBar(ch.my_percent),
                    el('div', { class: 'muted small' }, `${fmtNum(ch.my_progress)} de ${fmtNum(ch.goal)} ${ch.unit} (${ch.my_percent}%)`)] : null,
                el('div', { class: 'muted small' }, `${ch.participant_count} participante(s)`)))),
        'Nenhum desafio por aqui ainda.');
}

window.openChallengeModal = function (ch = null, suggest = false) {
    editingChallengeId = ch ? ch.id : null;
    suggestingChallenge = suggest;
    setError('challenge-error', '');
    document.getElementById('ch-heading').textContent = ch ? 'Editar desafio' : (suggest ? 'Sugerir desafio' : 'Novo desafio');
    document.getElementById('ch-submit').textContent = suggest ? 'Enviar sugestão' : 'Salvar';
    document.getElementById('ch-suggest-hint').style.display = suggest ? 'block' : 'none';
    const set = (id, v) => { document.getElementById(id).value = v ?? ''; };
    set('ch-name', ch && ch.name); set('ch-desc', ch && ch.description);
    set('ch-metric', ch ? ch.metric : 'distance_km'); set('ch-goal', ch && Number(ch.goal));
    set('ch-start', ch ? ch.starts_on : new Date().toISOString().slice(0, 10)); set('ch-end', ch && ch.ends_on);
    document.getElementById('ch-metric').disabled = !!ch;   // o tipo de meta não muda depois de criado
    closeModal('modal-challenge-detail');
    openModal('modal-challenge');
};

window.submitChallenge = async function (e) {
    e.preventDefault();
    setError('challenge-error', '');
    const val = id => document.getElementById(id).value;
    const body = {
        name: val('ch-name'), description: val('ch-desc'), goal: val('ch-goal'),
        starts_on: val('ch-start'), ends_on: val('ch-end'),
    };
    const editing = editingChallengeId !== null;
    if (!editing) body.metric = val('ch-metric');
    const url = editing ? `/challenges/${editingChallengeId}`
        : `/communities/${currentCommunity.id}/${suggestingChallenge ? 'challenge-suggestions' : 'challenges'}`;
    const r = await api(url, { method: editing ? 'PATCH' : 'POST', body });
    if (!r.ok) { setError('challenge-error', errorText(r.data)); return false; }
    closeModal('modal-challenge');
    toast(editing ? 'Desafio atualizado.' : (suggestingChallenge ? 'Sugestão enviada ao líder.' : 'Desafio criado!'));
    loadChallenges();
    return false;
};

window.openChallenge = async function (id) {
    openChallengeId = id;
    const r = await api(`/challenges/${id}`);
    if (!r.ok) return toast(errorText(r.data), true);
    const ch = r.data;
    const body = document.getElementById('chd-body');
    const children = [
        el('div', { class: 'tag-row' }, el('span', { class: 'badge status-' + ch.status }, STATUS_LABEL[ch.status])),
        el('h2', {}, ch.name),
        el('p', {}, ch.description || 'Sem descrição.'),
        el('div', { class: 'card-meta' },
            el('span', {}, `Meta: ${fmtNum(ch.goal)} ${ch.unit}`),
            el('span', {}, `${fmtDay(ch.starts_on)} – ${fmtDay(ch.ends_on)}`)),
        el('p', { class: 'muted small' }, `Criado por ${ch.created_by.name}`),
    ];

    if (ch.is_participant) {
        children.push(el('h4', {}, 'Meu progresso'), progressBar(ch.my_percent),
            el('p', { class: 'muted small' }, `${fmtNum(ch.my_progress)} de ${fmtNum(ch.goal)} ${ch.unit} (${ch.my_percent}%)`));
        if (ch.status === 'em_andamento') {
            children.push(el('button', {
                class: 'btn btn-primary', type: 'button', onclick: () => startChallengePost(ch),
            }, el('i', { class: 'fas fa-pen' }), ' Registrar participação'));
        }
        if (ch.my_entries.length) {
            children.push(el('p', { class: 'muted small', style: 'margin-top:8px;' }, 'Meus registros:'),
                el('ul', { class: 'plain-list small' }, ch.my_entries.map(en =>
                    el('li', {}, `${fmtDay(en.date)} · ${fmtNum(en.value)} ${ch.unit}${en.post ? '' : ' (registro antigo)'}`))));
        }
    } else if (ch.status !== 'encerrado') {
        children.push(el('button', {
            class: 'btn btn-primary', type: 'button', onclick: async () => {
                const res = await api(`/challenges/${ch.id}/join`, { method: 'POST' });
                toast(res.ok ? 'Você entrou no desafio!' : errorText(res.data), !res.ok);
                if (res.ok) { openChallenge(ch.id); loadChallenges(); }
            },
        }, 'Participar do desafio'));
        if (ch.status === 'em_andamento') {
            children.push(el('button', {
                class: 'btn btn-outline', type: 'button', style: 'margin-top:8px;', onclick: () => startChallengePost(ch),
            }, 'Registrar participação (publicar)'));
        }
    }

    children.push(el('h4', { style: 'margin-top:18px;' }, `Andamento coletivo: ${fmtNum(ch.collective_progress)} ${ch.unit}`),
        ch.participants.length
            ? el('ul', { class: 'plain-list board' }, ch.participants.map(p =>
                el('li', {}, avatarEl(p.user, 'sm'),
                    el('div', { class: 'board-info' },
                        el('div', {}, p.user.name, ' ', el('span', { class: 'muted small' }, `${fmtNum(p.progress)} ${ch.unit}`)),
                        progressBar(p.percent)))))
            : el('p', { class: 'muted' }, 'Ninguém entrou no desafio ainda.'));

    children.push(el('h4', { style: 'margin-top:18px;' }, 'Publicações do desafio'), el('div', { id: 'chd-posts' }));

    if (isLeader()) {
        children.push(el('div', { class: 'btn-row', style: 'margin-top:18px;' },
            el('button', { class: 'btn btn-outline', type: 'button', onclick: () => openChallengeModal(ch) }, 'Editar'),
            el('button', {
                class: 'btn btn-outline btn-danger', type: 'button', onclick: async () => {
                    if (!confirm('Excluir este desafio?')) return;
                    const res = await api(`/challenges/${ch.id}`, { method: 'DELETE' });
                    if (!res.ok) return toast(errorText(res.data), true);
                    closeModal('modal-challenge-detail');
                    toast('Desafio excluído.');
                    loadChallenges();
                },
            }, 'Excluir')));
    }
    body.replaceChildren(...children);
    openModal('modal-challenge-detail');
    loadChallengePosts(ch.id);
};

async function loadChallengePosts(id) {
    const r = await api(`/challenges/${id}/posts`);
    const box = document.getElementById('chd-posts');
    if (!box) return;
    if (!r.ok) return box.replaceChildren(el('p', { class: 'form-error' }, errorText(r.data)));
    const rows = r.data.results.map(p => el('div', { class: 'post' },
        el('div', { class: 'post-head' },
            el('div', { class: 'clickable', onclick: () => openMemberModal(p.author, p.author_role) }, avatarEl(p.author, 'sm')),
            el('div', { class: 'post-who' }, el('div', { class: 'who-name' }, p.author.name),
                el('div', { class: 'muted small' }, formatDate(p.created_at)))),
        p.text ? el('p', { class: 'post-text' }, p.text) : null,
        p.image_url ? el('img', { class: 'post-img', src: p.image_url, alt: 'Foto da publicação', loading: 'lazy' }) : null,
        p.challenge && p.challenge.value !== null ? el('span', { class: 'badge' }, `${fmtNum(p.challenge.value)} ${p.challenge.unit}`) : null));
    fillList('chd-posts', rows, 'Ainda não há publicações neste desafio.');
}

/* ---------- Integrantes ---------- */
async function loadMembers() {
    const r = await api(`/communities/${currentCommunity.id}/members`);
    if (!r.ok) return toast(errorText(r.data), true);
    const rows = r.data.map(m => {
        const u = m.user;
        const mine = currentUser && u.id === currentUser.id;
        const actions = [];
        if (!mine) {
            actions.push(el('button', { class: 'btn btn-outline btn-sm', type: 'button', onclick: () => startChatWith(u.id) }, 'Conversar'));
        }
        if (isLeader() && m.role !== 'leader') {
            actions.push(el('button', {
                class: 'btn btn-outline btn-sm', type: 'button',
                onclick: () => changeRole(u.id, m.role === 'moderator' ? 'member' : 'moderator'),
            }, m.role === 'moderator' ? 'Remover moderador' : 'Tornar moderador'),
                el('button', { class: 'btn btn-outline btn-sm btn-danger', type: 'button', onclick: () => removeMember(u) }, 'Remover'));
        }
        return el('div', { class: 'member-row' },
            el('div', { class: 'clickable', onclick: () => openMemberModal(u, m.role) }, avatarEl(u, 'md')),
            el('div', { class: 'member-info' },
                el('div', { class: 'who-name clickable', onclick: () => openMemberModal(u, m.role) }, u.name, mine ? ' (você)' : ''),
                el('div', { class: 'tag-row' }, roleTag(m.role) || el('span', { class: 'muted small' }, 'Membro'))),
            el('div', { class: 'btn-row wrap' }, actions));
    });
    fillList('member-list', rows, 'Sem integrantes.');
}

async function changeRole(userId, role) {
    const r = await api(`/communities/${currentCommunity.id}/members/${userId}`, { method: 'PATCH', body: { role } });
    toast(r.ok ? 'Permissão atualizada.' : errorText(r.data), !r.ok);
    if (r.ok) loadMembers();
}

async function removeMember(user) {
    if (!confirm(`Remover ${user.name} da comunidade?`)) return;
    const r = await api(`/communities/${currentCommunity.id}/members/${user.id}`, { method: 'DELETE' });
    toast(r.ok ? 'Membro removido.' : errorText(r.data), !r.ok);
    if (r.ok) { currentCommunity.member_count -= 1; renderCommunityHeader(); loadMembers(); }
}

/* ---------- Inicialização ---------- */
document.addEventListener('DOMContentLoaded', () => {
    document.getElementById('community-search').addEventListener('input', () => {
        clearTimeout(searchCommTimer);
        searchCommTimer = setTimeout(() => loadCommunities(true), 300);
    });
    document.getElementById('community-more').addEventListener('click', () => { communityPage += 1; loadCommunities(false); });
    document.getElementById('post-more').addEventListener('click', () => { postPage += 1; loadPosts(false); });
    document.getElementById('post-tag-toggle').addEventListener('click', () => {
        const box = document.getElementById('post-tags-box');
        box.style.display = box.style.display === 'none' ? 'block' : 'none';
    });
    document.getElementById('post-challenge-cancel').addEventListener('click', () => { composerChallenge = null; renderComposerChallenge(); });
    document.getElementById('reject-form').addEventListener('submit', async ev => {
        ev.preventDefault();
        const res = await reviewSuggestion(rejectingSuggestion, 'reject', document.getElementById('reject-reason').value);
        if (res.error) return setError('reject-error', res.error);
        closeModal('modal-reject');
    });
    postImageInput().addEventListener('change', () => {
        const f = postImageInput().files[0];
        document.getElementById('post-image-name').textContent = f ? f.name : '';
    });
});

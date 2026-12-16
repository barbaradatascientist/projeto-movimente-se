/* Parte social: amigos (busca, solicitações, lista), perfil de outras pessoas, convites para atividades
 * e notificações. Depende das utilidades de script.js (api, el, toast, avatarEl...). */

/* ======================= Amigos: ações ======================= */
async function friendAction(promise, okMsg, after) {
    const r = await promise;
    toast(r.ok ? okMsg : errorText(r.data), !r.ok);
    if (r.ok && after) after();
    return r;
}

const sendFriendRequest = (id, after) =>
    friendAction(api('/friends/requests', { method: 'POST', body: { user_id: id } }), 'Solicitação enviada.', after);
const answerRequest = (reqId, action, after) => friendAction(
    api(`/friends/requests/${reqId}/${action}`, { method: 'POST' }),
    { accept: 'Agora vocês são amigos!', decline: 'Solicitação recusada.', cancel: 'Solicitação cancelada.' }[action], after);
const removeFriend = (user, after) => {
    if (!confirm(`Desfazer a amizade com ${user.name}?`)) return;
    return friendAction(api(`/friends/${user.id}`, { method: 'DELETE' }), 'Amizade desfeita.', after);
};

// Botões que dependem da relação (none | request_sent | request_received | friend).
function relationButtons(user, after) {
    const btn = (label, fn, cls = 'btn-outline') =>
        el('button', { class: `btn ${cls} btn-sm`, type: 'button', onclick: fn }, label);
    switch (user.relation) {
        case 'friend': return [btn('Desfazer amizade', () => removeFriend(user, after), 'btn-outline btn-danger')];
        case 'request_sent': return [btn('Cancelar solicitação', () => answerRequest(user.request_id, 'cancel', after))];
        case 'request_received': return [
            btn('Aceitar', () => answerRequest(user.request_id, 'accept', after), 'btn-primary'),
            btn('Recusar', () => answerRequest(user.request_id, 'decline', after))];
        case 'none': return [btn('Adicionar amigo', () => sendFriendRequest(user.id, after), 'btn-primary')];
        default: return [];
    }
}

function personRow(user, actions, onOpen) {
    return el('div', { class: 'member-row' },
        el('div', { class: 'clickable', onclick: onOpen }, avatarEl(user, 'md')),
        el('div', { class: 'member-info' },
            el('div', { class: 'who-name clickable', onclick: onOpen }, user.name)),
        el('div', { class: 'btn-row wrap' }, actions));
}

const openPerson = user => () => openMemberModal(user);

/* ======================= Aba Amigos (Chat) ======================= */
let friendSearchTimer = null;

window.loadFriendsPanel = async function () {
    const [recv, sent, list] = await Promise.all([
        api('/friends/requests'), api('/friends/requests?direction=sent'), api('/friends')]);
    const refresh = () => { loadFriendsPanel(); searchPeople(); };
    if (recv.ok) fillList('friend-requests', recv.data.map(q => personRow(q.from_user, [
        el('button', { class: 'btn btn-primary btn-sm', type: 'button', onclick: () => answerRequest(q.id, 'accept', refresh) }, 'Aceitar'),
        el('button', { class: 'btn btn-outline btn-sm', type: 'button', onclick: () => answerRequest(q.id, 'decline', refresh) }, 'Recusar'),
    ], openPerson(q.from_user))), 'Nenhuma solicitação pendente.');
    if (sent.ok) fillList('friend-sent', sent.data.map(q => personRow(q.to_user, [
        el('button', { class: 'btn btn-outline btn-sm', type: 'button', onclick: () => answerRequest(q.id, 'cancel', refresh) }, 'Cancelar'),
    ], openPerson(q.to_user))), 'Nenhuma solicitação enviada.');
    if (list.ok) fillList('friend-list', list.data.map(f => personRow(f, [
        el('button', { class: 'btn btn-primary btn-sm', type: 'button', onclick: () => startChatWith(f.id) }, 'Conversar'),
        el('button', { class: 'btn btn-outline btn-sm btn-danger', type: 'button', onclick: () => removeFriend(f, refresh) }, 'Desfazer'),
    ], openPerson(f))), 'Você ainda não tem amigos. Busque alguém pelo nome ou e-mail.');
};

async function searchPeople() {
    const q = document.getElementById('friend-search').value.trim();
    const box = document.getElementById('friend-results');
    if (q.length < 2) return box.replaceChildren();
    const r = await api('/users/search?q=' + encodeURIComponent(q));
    if (!r.ok) return box.replaceChildren(el('p', { class: 'form-error' }, errorText(r.data)));
    const after = () => { loadFriendsPanel(); searchPeople(); };
    box.replaceChildren(el('h4', { class: 'section-title' }, 'Resultados'),
        ...(r.data.length ? r.data.map(u => personRow(u, relationButtons(u, after), openPerson(u)))
            : [el('p', { class: 'empty-state' }, 'Ninguém encontrado. Dica: para achar por e-mail, digite o endereço completo.')]));
}

window.openFriendsTab = function () {
    document.querySelectorAll('.nav-item').forEach(n => n.classList.toggle('active', n.dataset.target === 'chat'));
    navigate('chat', 'chat');
    setChatTab('friends');
};

/* ======================= Amigos no perfil ======================= */
window.loadProfileFriends = async function () {
    const r = await api('/friends');
    if (!r.ok) return;
    document.getElementById('profile-friend-count').textContent = r.data.length ? `(${r.data.length})` : '';
    fillList('profile-friends', r.data.map(f => personRow(f, [
        el('button', { class: 'btn btn-primary btn-sm', type: 'button', onclick: () => startChatWith(f.id) }, 'Conversar'),
    ], openPerson(f))), 'Você ainda não tem amigos.');
};

/* ======================= Perfil de outra pessoa ======================= */
// Aberto ao tocar na foto/nome de autores de publicações, comentários, integrantes e amigos.
window.openMemberModal = async function (user, role) {
    const body = document.getElementById('mm-body');
    const render = (info) => {
        const mine = currentUser && info.id === currentUser.id;
        const actions = [];
        if (!mine) {
            if (info.can_message) {
                actions.push(el('button', {
                    class: 'btn btn-primary', type: 'button',
                    onclick: () => { closeModal('modal-member'); startChatWith(info.id); },
                }, el('i', { class: 'fas fa-comment-dots' }), ' Enviar mensagem'));
            }
            actions.push(...relationButtons(info, reload));
        }
        body.replaceChildren(
            el('div', { style: 'display:flex;justify-content:center;margin:10px 0;' }, avatarEl(info, 'xl')),
            el('h3', {}, info.name),
            el('div', { class: 'tag-row', style: 'justify-content:center;' }, roleTag(role),
                info.relation === 'friend' ? el('span', { class: 'badge' }, 'Amigo') : null),
            mine ? el('p', { class: 'muted' }, 'Este é o seu perfil.') : null,
            !mine && !info.can_message && info.relation !== 'friend'
                ? el('p', { class: 'muted small' }, 'Para conversar, adicione como amigo ou participem de uma mesma comunidade.') : null,
            el('div', { class: 'btn-col' }, actions));
    };
    const reload = async () => {
        const r = await api(`/users/${user.id}`);
        if (r.ok) render(r.data);
        if (window.loadFriendsPanel && chatTab === 'friends') loadFriendsPanel();
    };
    body.replaceChildren(el('p', { class: 'muted' }, 'Carregando...'));
    openModal('modal-member');
    const r = await api(`/users/${user.id}`);
    if (!r.ok) { closeModal('modal-member'); return toast(errorText(r.data), true); }
    render(r.data);
};

/* ======================= Convidar amigos para atividade ======================= */
window.openInviteModal = async function (trail) {
    const box = document.getElementById('invite-list');
    box.replaceChildren(el('p', { class: 'muted' }, 'Carregando...'));
    openModal('modal-invite');
    const r = await api(`/trails/${trail.id}/invitable-friends`);
    if (!r.ok) return box.replaceChildren(el('p', { class: 'form-error' }, errorText(r.data)));
    if (!r.data.length) {
        return box.replaceChildren(el('p', { class: 'empty-state' },
            'Você ainda não tem amigos para convidar. Adicione amigos na aba Chat > Amigos.'));
    }
    box.replaceChildren(...r.data.map(f => {
        const btn = el('button', { class: 'btn btn-primary btn-sm', type: 'button' }, 'Convidar');
        btn.disabled = !f.can_invite;
        btn.addEventListener('click', async () => {
            const res = await api(`/trails/${trail.id}/invitations`, { method: 'POST', body: { user_id: f.id } });
            toast(res.ok ? `Convite enviado para ${f.name}.` : errorText(res.data), !res.ok);
            if (res.ok) { btn.disabled = true; btn.textContent = 'Convidado'; }
        });
        return el('div', { class: 'member-row' }, avatarEl(f, 'md'),
            el('div', { class: 'member-info' }, el('div', { class: 'who-name' }, f.name),
                f.reason ? el('div', { class: 'muted small' }, f.reason) : null),
            btn);
    }));
};

/* ======================= Notificações ======================= */
const NOTIF_POLL_MS = 15000;
let notifTimer = null;

window.startNotifications = function () {
    document.getElementById('notif-bell').style.display = 'flex';
    refreshNotifications();
    clearInterval(notifTimer);
    notifTimer = setInterval(refreshNotifications, NOTIF_POLL_MS);
};

window.stopNotifications = function () {
    clearInterval(notifTimer);
    notifTimer = null;
    document.getElementById('notif-bell').style.display = 'none';
    closeModal('modal-notifications');
};

function setBadge(count) {
    const badge = document.getElementById('notif-badge');
    badge.textContent = count > 99 ? '99+' : String(count);
    badge.style.display = count ? 'flex' : 'none';
}

window.refreshNotifications = async function () {
    if (!currentUser) return;
    const r = await api('/notifications/unread-count');
    if (r.ok) setBadge(r.data.count);
};

async function openNotifications() {
    openModal('modal-notifications');
    const box = document.getElementById('notif-list');
    const r = await api('/notifications');
    if (!r.ok) return box.replaceChildren(el('p', { class: 'form-error' }, errorText(r.data)));
    const items = r.data.results.map(n => el('div', {
        class: 'notif-item' + (n.read ? '' : ' unread'), onclick: () => followNotification(n),
    }, n.actor ? avatarEl(n.actor, 'sm') : el('div', { class: 'avatar avatar-sm' }, el('i', { class: 'fas fa-bell' })),
        el('div', { class: 'notif-body' }, el('div', {}, n.text),
            el('div', { class: 'muted small' }, formatDate(n.updated_at)))));
    fillList('notif-list', items, 'Nenhuma notificação por enquanto.');
}

// Marca como lida e leva à funcionalidade relacionada.
async function followNotification(n) {
    const r = await api(`/notifications/${n.id}/read`, { method: 'POST' });
    if (r.ok) setBadge(r.data.count);
    closeModal('modal-notifications');
    const t = n.target;
    const nav = target => document.querySelectorAll('.nav-item').forEach(i => i.classList.toggle('active', i.dataset.target === target));
    if (t.screen === 'friends') return openFriendsTab();
    if (t.screen === 'trail') { nav('home'); navigate('home', 'home'); return openDetails(t.trail_id); }
    if (t.screen === 'activity_chat') return openActivityChat(t.trail_id);
    if (t.screen === 'conversation') {
        const convs = await api('/chat/conversations');
        const conv = convs.ok && convs.data.find(c => c.id === t.conversation_id);
        nav('chat');
        return conv ? openChat(conv) : (navigate('chat', 'chat'), setChatTab('conversations'));
    }
    if (t.screen === 'community') {
        nav('community');
        await openCommunity(t.community_id);
        if (t.section && currentCommunity && currentCommunity.my_role) setCommunitySection(t.section);
    }
}

document.addEventListener('DOMContentLoaded', () => {
    document.getElementById('notif-bell').addEventListener('click', openNotifications);
    // clicar fora do painel (no fundo) também fecha
    document.getElementById('modal-notifications').addEventListener('click', ev => {
        if (ev.target.id === 'modal-notifications') closeModal('modal-notifications');
    });
    document.getElementById('notif-read-all').addEventListener('click', async () => {
        const r = await api('/notifications/read-all', { method: 'POST' });
        if (r.ok) { setBadge(0); openNotifications(); }
    });
    document.getElementById('friend-search').addEventListener('input', () => {
        clearTimeout(friendSearchTimer);
        friendSearchTimer = setTimeout(searchPeople, 300);
    });
});

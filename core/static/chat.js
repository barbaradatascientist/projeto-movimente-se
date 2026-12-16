/* Chat: conversas individuais e chat em grupo das atividades.
 * Atualiza por consulta periódica (polling), não em tempo real. */

const CHAT_POLL_MS = 4000;
let chatRoom = null;        // { kind: 'private'|'activity', id, closed, reason }
let chatLastId = 0;
let chatTimer = null;
let chatTab = 'conversations';

window.stopChatPolling = function () {
    clearInterval(chatTimer);
    chatTimer = null;
};

const roomBase = () => chatRoom.kind === 'activity'
    ? `/chat/activities/${chatRoom.id}` : `/chat/conversations/${chatRoom.id}`;

/* ---------- Abas: Conversas | Atividades | Amigos ---------- */
window.setChatTab = function (tab) {
    chatTab = tab;
    document.querySelectorAll('[data-chat-tab]').forEach(b => b.classList.toggle('active', b.dataset.chatTab === tab));
    document.getElementById('chat-list').style.display = tab === 'conversations' ? 'block' : 'none';
    document.getElementById('chat-activities').style.display = tab === 'activities' ? 'block' : 'none';
    document.getElementById('chat-friends').style.display = tab === 'friends' ? 'block' : 'none';
    if (tab === 'conversations') loadConversationList();
    if (tab === 'activities') loadActivityChats();
    if (tab === 'friends' && window.loadFriendsPanel) loadFriendsPanel();
};

// Chamado pela navegação ao abrir a aba Chat: recarrega a aba atual.
window.loadConversations = function () { setChatTab(chatTab); };

/* ---------- Lista de conversas individuais ---------- */
async function loadConversationList() {
    const r = await api('/chat/conversations');
    if (!r.ok) return fillList('chat-list', [], errorText(r.data));
    fillList('chat-list', r.data.map(c =>
        el('div', { class: 'chat-item', onclick: () => openChat(c) },
            avatarEl(c.other_user, 'md'),
            el('div', { class: 'chat-info' },
                el('div', { class: 'chat-name' }, c.other_user.name),
                el('div', { class: 'chat-msg' }, c.last_message
                    ? (c.last_message.mine ? 'Você: ' : '') + c.last_message.text : 'Nenhuma mensagem ainda')),
            c.last_message ? el('div', { class: 'chat-time' }, formatDate(c.last_message.created_at)) : null)),
        'Nenhuma conversa ainda. Toque na foto ou no nome de alguém (comunidades ou amigos) para enviar a primeira mensagem.');
}

/* ---------- Lista de chats das atividades ---------- */
const CLOSED_LABEL = { cancelada: 'Atividade cancelada', realizada: 'Atividade realizada', encerrada: 'Chat encerrado' };

async function loadActivityChats() {
    const r = await api('/chat/activities');
    if (!r.ok) return fillList('chat-activities', [], errorText(r.data));
    fillList('chat-activities', r.data.map(a =>
        el('div', { class: 'chat-item' + (a.closed ? ' closed' : ''), onclick: () => openActivityChat(a.id) },
            el('div', { class: 'avatar avatar-md avatar-activity' }, el('i', { class: 'fas fa-people-group' })),
            el('div', { class: 'chat-info' },
                el('div', { class: 'chat-name' }, a.name, ' ',
                    a.closed ? el('span', { class: 'badge status-encerrado' }, 'Encerrado') : null),
                el('div', { class: 'chat-msg' }, a.last_message
                    ? `${a.last_message.sender.name}: ${a.last_message.text}`
                    : `${a.activity_label} · ${formatDate(a.starts_at)}`)),
            a.last_message ? el('div', { class: 'chat-time' }, formatDate(a.last_message.created_at)) : null)),
        'Você ainda não participa de nenhuma atividade. Ao se inscrever em uma, o chat dela aparece aqui.');
}

/* ---------- Abrir conversas ---------- */
window.startChatWith = async function (userId) {
    const r = await api('/chat/conversations', { method: 'POST', body: { user_id: userId } });
    if (!r.ok) return toast(errorText(r.data), true);   // reaproveita a conversa se já existir (200)
    document.querySelectorAll('.nav-item').forEach(n => n.classList.toggle('active', n.dataset.target === 'chat'));
    openChat(r.data);
};

window.openChat = async function (conv) {
    chatRoom = { kind: 'private', id: conv.id, closed: false };
    document.getElementById('room-name').textContent = conv.other_user.name;
    document.getElementById('room-avatar').replaceChildren(avatarEl(conv.other_user, 'sm'));
    document.getElementById('room-info').style.display = 'none';
    await enterRoom('Diga olá! Só vocês dois veem esta conversa.');
};

window.openActivityChat = async function (trailId) {
    const info = await api(`/chat/activities/${trailId}`);
    if (!info.ok) return toast(errorText(info.data), true);
    const a = info.data;
    chatRoom = { kind: 'activity', id: a.id, closed: a.closed, reason: a.closed_reason, info: a };
    document.querySelectorAll('.nav-item').forEach(n => n.classList.toggle('active', n.dataset.target === 'chat'));
    document.getElementById('room-name').textContent = a.name;
    document.getElementById('room-avatar').replaceChildren(
        el('div', { class: 'avatar avatar-sm avatar-activity' }, el('i', { class: 'fas fa-people-group' })));
    const infoBtn = document.getElementById('room-info');
    infoBtn.style.display = 'inline-block';
    infoBtn.onclick = () => showActivityInfo(chatRoom.info);
    await enterRoom('Ninguém escreveu ainda. Combine os detalhes com o grupo!');
};

async function enterRoom(emptyText) {
    chatLastId = 0;
    navigate('chat-room', 'chat');
    setError('room-error', '');
    const banner = document.getElementById('room-banner');
    banner.style.display = chatRoom.closed ? 'block' : 'none';
    banner.textContent = chatRoom.closed
        ? `${CLOSED_LABEL[chatRoom.reason] || 'Chat encerrado'}: novas mensagens estão bloqueadas, mas o histórico continua disponível.` : '';
    document.getElementById('room-form').style.display = chatRoom.closed ? 'none' : 'flex';
    const box = document.getElementById('room-messages');
    box.replaceChildren();
    const r = await api(`${roomBase()}/messages`);
    if (!r.ok) return setError('room-error', errorText(r.data));
    if (!r.data.length) box.append(el('p', { class: 'empty-state' }, emptyText));
    appendMessages(r.data);
    box.scrollTop = box.scrollHeight;
    stopChatPolling();
    if (!chatRoom.closed) chatTimer = setInterval(pollMessages, CHAT_POLL_MS);
    if (window.refreshNotifications) refreshNotifications();   // abrir o chat marca os avisos dele como lidos
}

function showActivityInfo(a) {
    const rows = a.participants.map(p => el('li', {}, avatarEl(p, 'sm'), el('span', {}, p.name, ' ',
        p.is_organizer ? el('span', { class: 'badge badge-leader' }, 'Organizador') : null)));
    document.getElementById('ai-body').replaceChildren(
        el('h2', {}, a.name),
        el('div', { class: 'tag-row' }, el('span', { class: 'badge badge-type' }, a.activity_label),
            a.visibility === 'comunidade' ? el('span', { class: 'badge badge-exclusive' }, `🔒 Exclusiva · ${a.community_name}`) : null,
            a.closed ? el('span', { class: 'badge status-encerrado' }, CLOSED_LABEL[a.closed_reason]) : null),
        el('p', { class: 'detail-meta' },
            `${formatDate(a.starts_at)} · ${a.city}/${a.state}` + (a.meeting_point ? ` · ${a.meeting_point}` : '')),
        el('p', {}, a.description || 'Sem descrição.'),
        el('strong', {}, `Participantes do chat (${a.participants.length})`),
        el('ul', { class: 'plain-list' }, rows),
        el('button', {
            class: 'btn btn-outline', type: 'button', style: 'margin-top:12px;',
            onclick: () => { closeModal('modal-activity-info'); openDetails(a.id); },
        }, 'Abrir página da atividade'));
    openModal('modal-activity-info');
}

/* ---------- Mensagens ---------- */
function messageBubble(m) {
    return el('div', { class: 'bubble-row' + (m.mine ? ' mine' : '') },
        m.mine ? null : avatarEl(m.sender, 'sm'),
        el('div', { class: 'bubble' },
            el('div', { class: 'bubble-text' }, m.text),
            el('div', { class: 'bubble-meta' }, `${m.sender.name} · ${formatDate(m.created_at)}`)));
}

function appendMessages(msgs) {
    msgs = msgs.filter(m => m.id > chatLastId);   // evita duplicar (envio x consulta periódica)
    if (!msgs.length) return;
    const box = document.getElementById('room-messages');
    const nearBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 80;
    box.querySelector('.empty-state')?.remove();
    msgs.forEach(m => box.append(messageBubble(m)));
    chatLastId = msgs[msgs.length - 1].id;
    if (nearBottom || msgs.some(m => m.mine)) box.scrollTop = box.scrollHeight;
}

async function pollMessages() {
    if (!chatRoom) return;
    const r = await api(`${roomBase()}/messages?after=${chatLastId}`);
    if (r.ok) appendMessages(r.data);
}

window.submitMessage = async function (e) {
    e.preventDefault();
    const input = document.getElementById('room-input');
    const text = input.value.trim();
    if (!text || !chatRoom) return false;
    setError('room-error', '');
    const r = await api(`${roomBase()}/messages`, { method: 'POST', body: { text } });
    if (!r.ok) {
        setError('room-error', errorText(r.data));
        if (r.status === 409) {   // o chat foi encerrado enquanto a tela estava aberta
            chatRoom.closed = true;
            document.getElementById('room-form').style.display = 'none';
            stopChatPolling();
        }
        return false;
    }
    input.value = '';
    appendMessages([r.data]);
    return false;
};

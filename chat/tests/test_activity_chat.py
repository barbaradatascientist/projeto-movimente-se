from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from chat.models import ActivityMessage
from communities.models import Community, Membership
from core.testing import BaseAPITest, make_friends, make_trail
from notifications.models import Notification
from trails.models import Enrollment


class ActivityChatTests(BaseAPITest):
    def setUp(self):
        self.guia = self.make_user('Guia')
        self.ana = self.make_user('Ana')
        self.beto = self.make_user('Beto')
        self.trail = make_trail(self.guia)
        Enrollment.objects.create(trail=self.trail, user=self.ana)

    def msgs(self, trail=None):
        return reverse('chat:activity-messages', args=[(trail or self.trail).pk])

    def say(self, who, text='Oi', trail=None):
        self.login(who)
        return self.client.post(self.msgs(trail), {'text': text}, format='json')

    def test_organizador_e_inscritos_conversam(self):
        self.assertEqual(self.say(self.ana, 'Levo lanche').status_code, 201)
        self.assertEqual(self.say(self.guia, 'Combinado').status_code, 201)
        history = self.client.get(self.msgs()).data
        self.assertEqual([m['text'] for m in history], ['Levo lanche', 'Combinado'])
        self.assertEqual((history[0]['sender']['name'], history[0]['mine']), ('Ana', False))
        self.assertIn('avatar_url', history[0]['sender'])

    def test_inscricao_da_acesso_e_cancelar_tira(self):
        self.login(self.beto)
        self.assertEqual(self.client.get(self.msgs()).status_code, 404)    # não inscrito
        self.client.post(reverse('trails:enroll', args=[self.trail.pk]))   # inscreve -> entra automaticamente
        self.assertEqual(self.client.get(self.msgs()).status_code, 200)
        self.client.delete(reverse('trails:enroll', args=[self.trail.pk]))
        self.assertEqual(self.client.get(self.msgs()).status_code, 404)

    def test_terceiros_nao_leem_nem_escrevem(self):
        self.say(self.ana, 'segredo')
        self.login(self.beto)
        self.assertEqual(self.client.get(self.msgs()).status_code, 404)
        self.assertEqual(self.say(self.beto).status_code, 404)
        self.assertEqual(self.client.get(reverse('chat:activity-chat', args=[self.trail.pk])).status_code, 404)

    def test_exclusiva_exige_ser_membro_mesmo_inscrito(self):
        com = Community.objects.create(name='Clube', created_by=self.guia)
        Membership.objects.create(community=com, user=self.guia, role='leader')
        m = Membership.objects.create(community=com, user=self.ana)
        t = make_trail(self.guia, visibility='comunidade', community=com)
        Enrollment.objects.create(trail=t, user=self.ana)
        self.assertEqual(self.say(self.ana, 'oi', t).status_code, 201)
        m.delete()   # saiu da comunidade: perde o acesso ao chat, mesmo inscrita
        self.assertEqual(self.say(self.ana, 'oi', t).status_code, 404)
        self.assertEqual(self.client.get(self.msgs(t)).status_code, 404)

    def test_encerrar_bloqueia_novas_mensagens_e_preserva_historico(self):
        self.say(self.ana, 'antes')
        self.login(self.guia)
        self.client.post(reverse('trails:cancel', args=[self.trail.pk]))
        res = self.say(self.ana, 'depois')
        self.assertEqual(res.status_code, 409)
        self.assertEqual(self.say(self.guia, 'depois').status_code, 409)
        self.assertEqual([m['text'] for m in self.client.get(self.msgs()).data], ['antes'])
        self.assertEqual(ActivityMessage.objects.count(), 1)
        self.assertTrue(Enrollment.objects.filter(trail=self.trail, user=self.ana, status='ativa').exists())
        lst = self.client.get(reverse('chat:activity-chats')).data
        self.assertEqual((lst[0]['closed'], lst[0]['closed_reason']), (True, 'cancelada'))

    def test_realizada_e_tempo_esgotado_tambem_encerram(self):
        passada = make_trail(self.guia, starts_at=timezone.now() - timedelta(hours=2))
        Enrollment.objects.create(trail=passada, user=self.ana)
        self.assertEqual(self.say(self.ana, 'ainda aberto', passada).status_code, 201)
        self.login(self.guia)
        self.client.post(reverse('trails:complete', args=[passada.pk]))
        self.assertEqual(self.say(self.ana, 'x', passada).status_code, 409)
        antiga = make_trail(self.guia, starts_at=timezone.now() - timedelta(hours=30))
        Enrollment.objects.create(trail=antiga, user=self.ana)
        res = self.say(self.ana, 'x', antiga)
        self.assertEqual(res.status_code, 409)
        self.assertEqual(self.client.get(self.msgs(antiga)).status_code, 200)   # histórico ok

    def test_info_e_lista(self):
        self.login(self.ana)
        info = self.client.get(reverse('chat:activity-chat', args=[self.trail.pk])).data
        self.assertEqual(info['name'], 'Pico')
        self.assertEqual({p['name']: p['is_organizer'] for p in info['participants']}, {'Guia': True, 'Ana': False})
        self.assertEqual(len(self.client.get(reverse('chat:activity-chats')).data), 1)
        self.login(self.beto)
        self.assertEqual(self.client.get(reverse('chat:activity-chats')).data, [])

    def test_notificacoes_agregadas_e_lidas_ao_abrir(self):
        self.say(self.ana, 'um'); self.say(self.ana, 'dois'); self.say(self.ana, 'tres')
        n = Notification.objects.get(user=self.guia, kind='activity_message')
        self.assertEqual(n.count, 3)
        self.assertFalse(Notification.objects.filter(user=self.ana, kind='activity_message').exists())
        self.login(self.guia)
        self.client.get(self.msgs())
        n.refresh_from_db()
        self.assertIsNotNone(n.read_at)

    def test_mensagem_vazia_e_apos(self):
        self.assertEqual(self.say(self.ana, '   ').status_code, 400)
        self.say(self.ana, 'a'); self.say(self.guia, 'b')
        first = self.client.get(self.msgs()).data[0]['id']
        self.assertEqual([m['text'] for m in self.client.get(self.msgs() + f'?after={first}').data], ['b'])


class PrivateChatWithFriendsTests(BaseAPITest):
    def test_amigos_conversam_sem_comunidade_e_notificam(self):
        a, b, c = self.make_user('A'), self.make_user('B'), self.make_user('C')
        make_friends(a, b)
        self.login(a)
        url = reverse('chat:conversations')
        self.assertEqual(self.client.post(url, {'user_id': c.id}, format='json').status_code, 403)
        cid = self.client.post(url, {'user_id': b.id}, format='json').data['id']
        msgs = reverse('chat:messages', args=[cid])
        self.client.post(msgs, {'text': 'oi'}, format='json')
        self.client.post(msgs, {'text': 'oi 2'}, format='json')
        n = Notification.objects.get(user=b, kind='private_message')
        self.assertEqual(n.count, 2)
        self.login(b)
        self.client.get(msgs)
        n.refresh_from_db()
        self.assertIsNotNone(n.read_at)

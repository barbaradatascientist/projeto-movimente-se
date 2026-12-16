from django.urls import reverse

from core.testing import BaseAPITest
from notifications import services
from notifications.models import Notification


class NotificationTests(BaseAPITest):
    def setUp(self):
        self.ana = self.make_user('Ana')
        self.beto = self.make_user('Beto')

    def test_nao_duplica_enquanto_nao_lida_e_agrega_mensagens(self):
        k = Notification.Kind.PRIVATE_MESSAGE
        for _ in range(3):
            services.notify(self.beto, k, 'pm:1', actor=self.ana, aggregate=True)
        self.assertEqual(Notification.objects.count(), 1)
        self.assertEqual(Notification.objects.get().count, 3)
        services.notify(self.beto, Notification.Kind.FRIEND_REQUEST, 'fr:1', actor=self.ana)
        services.notify(self.beto, Notification.Kind.FRIEND_REQUEST, 'fr:1', actor=self.ana)   # sem aggregate
        self.assertEqual(Notification.objects.filter(dedupe_key='fr:1').count(), 1)
        self.assertEqual(Notification.objects.get(dedupe_key='fr:1').count, 1)

    def test_nao_avisa_a_si_mesmo_e_apos_leitura_cria_novo(self):
        self.assertIsNone(services.notify(self.ana, 'post_like', 'x', actor=self.ana))
        services.notify(self.beto, 'private_message', 'pm:1', actor=self.ana, aggregate=True)
        services.mark_read(self.beto, key='pm:1')
        services.notify(self.beto, 'private_message', 'pm:1', actor=self.ana, aggregate=True)
        self.assertEqual(Notification.objects.filter(user=self.beto).count(), 2)

    def test_api_lista_conta_e_marca_como_lida(self):
        n = services.notify(self.beto, 'friend_request', 'fr:1', actor=self.ana)
        self.login(self.beto)
        listing = self.client.get(reverse('notifications:list')).data['results']
        self.assertEqual(listing[0]['target'], {'screen': 'friends'})
        self.assertIn('Ana', listing[0]['text'])
        self.assertEqual(self.client.get(reverse('notifications:unread-count')).data['count'], 1)
        self.assertEqual(self.client.post(reverse('notifications:read', args=[n.id])).data['count'], 0)
        self.assertEqual(self.client.get(reverse('notifications:list') + '?unread=true').data['count'], 0)

    def test_so_o_dono_marca_e_ve(self):
        n = services.notify(self.beto, 'friend_request', 'fr:1', actor=self.ana)
        self.login(self.ana)
        self.assertEqual(self.client.post(reverse('notifications:read', args=[n.id])).status_code, 404)
        self.assertEqual(self.client.get(reverse('notifications:list')).data['count'], 0)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(reverse('notifications:list')).status_code, 403)

    def test_marcar_todas(self):
        services.notify(self.beto, 'friend_request', 'a', actor=self.ana)
        services.notify(self.beto, 'friend_request', 'b', actor=self.ana)
        self.login(self.beto)
        self.client.post(reverse('notifications:read-all'))
        self.assertEqual(self.client.get(reverse('notifications:unread-count')).data['count'], 0)

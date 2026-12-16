from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from communities.models import Community, Membership
from core.testing import BaseAPITest
from trails.models import Enrollment, Trail


class VisibilityTests(BaseAPITest):
    def setUp(self):
        self.guia = self.make_user('Guia')
        self.membro = self.make_user('Membro')
        self.fora = self.make_user('Fora')
        self.community = Community.objects.create(name='Clube', created_by=self.guia)
        Membership.objects.create(community=self.community, user=self.guia, role='leader')
        Membership.objects.create(community=self.community, user=self.membro)

    def payload(self, **over):
        data = {'name': 'Caminhada', 'activity_type': 'caminhada', 'difficulty': 'facil', 'city': 'BH', 'state': 'MG',
                'starts_at': (timezone.now() + timedelta(days=3)).isoformat(), 'max_participants': 5}
        data.update(over)
        return data

    def create(self, user, **over):
        self.login(user)
        return self.client.post(reverse('trails:list-create'), self.payload(**over), format='json')

    def exclusive(self):
        res = self.create(self.guia, visibility='comunidade', community=self.community.pk)
        self.assertEqual(res.status_code, 201, res.data)
        return res.data['id']

    def test_cria_atividade_exclusiva_de_comunidade_propria(self):
        res = self.create(self.guia, visibility='comunidade', community=self.community.pk)
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data['community_name'], 'Clube')

    def test_exclusiva_exige_comunidade_e_membro(self):
        self.assertEqual(self.create(self.guia, visibility='comunidade').status_code, 400)
        res = self.create(self.fora, visibility='comunidade', community=self.community.pk)
        self.assertEqual(res.status_code, 400)

    def test_publica_ignora_comunidade(self):
        res = self.create(self.guia, visibility='publica', community=self.community.pk)
        self.assertEqual(res.status_code, 201)
        self.assertIsNone(res.data['community'])

    def test_tag_de_organizador_em_comunidade(self):
        res = self.create(self.guia)
        self.assertTrue(res.data['organizer_in_community'])
        self.assertEqual(res.data['organizer_communities'], ['Clube'])
        self.assertFalse(self.create(self.fora).data['organizer_in_community'])
        listing = self.client.get(reverse('trails:list-create')).data['results']
        self.assertEqual(sorted(t['organizer_in_community'] for t in listing), [False, True])

    def test_exclusiva_so_aparece_para_membros(self):
        tid = self.exclusive()
        public_id = self.create(self.guia).data['id']
        list_url = reverse('trails:list-create')
        detail = reverse('trails:detail', args=[tid])
        self.client.force_authenticate(None)
        self.assertEqual([t['id'] for t in self.client.get(list_url).data['results']], [public_id])
        self.assertEqual(self.client.get(detail).status_code, 404)
        self.login(self.fora)
        self.assertEqual(self.client.get(list_url).data['count'], 1)
        self.assertEqual(self.client.get(detail).status_code, 404)
        self.login(self.membro)
        self.assertEqual(self.client.get(list_url).data['count'], 2)
        self.assertEqual(self.client.get(detail).status_code, 200)

    def test_inscricao_em_exclusiva_so_para_membros(self):
        tid = self.exclusive()
        url = reverse('trails:enroll', args=[tid])
        self.login(self.fora)
        self.assertEqual(self.client.post(url).status_code, 404)
        self.login(self.membro)
        self.assertEqual(self.client.post(url).status_code, 201)
        self.assertEqual(self.client.post(url).status_code, 409)
        self.assertEqual(Enrollment.objects.filter(trail_id=tid).count(), 1)
        detail = self.client.get(reverse('trails:detail', args=[tid])).data
        self.assertEqual(detail['enrolled_count'], 1)

    def test_quem_saiu_da_comunidade_ainda_cancela_a_inscricao(self):
        tid = self.exclusive()
        self.login(self.membro)
        self.client.post(reverse('trails:enroll', args=[tid]))
        Membership.objects.filter(user=self.membro).delete()
        self.assertEqual(self.client.delete(reverse('trails:enroll', args=[tid])).status_code, 204)

    def test_so_o_criador_exclui_e_edita(self):
        tid = self.create(self.guia).data['id']
        url = reverse('trails:detail', args=[tid])
        self.login(self.membro)
        self.assertEqual(self.client.delete(url).status_code, 403)
        self.assertEqual(self.client.patch(url, {'name': 'x'}, format='json').status_code, 403)
        self.login(self.guia)
        self.assertEqual(self.client.patch(url, {'name': 'Novo'}, format='json').status_code, 200)
        self.assertEqual(self.client.delete(url).status_code, 204)

    def test_editar_para_exclusiva_e_voltar_para_publica(self):
        tid = self.create(self.guia).data['id']
        url = reverse('trails:detail', args=[tid])
        res = self.client.patch(url, {'visibility': 'comunidade', 'community': self.community.pk}, format='json')
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(Trail.objects.get(pk=tid).community_id, self.community.pk)
        self.client.patch(url, {'visibility': 'publica'}, format='json')
        self.assertIsNone(Trail.objects.get(pk=tid).community_id)

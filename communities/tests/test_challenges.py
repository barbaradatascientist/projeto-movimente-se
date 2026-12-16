from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from trails.models import ActivityType, TrackRecord, Trail

from .test_communities import CommunityBase


class ChallengeTests(CommunityBase):
    def payload(self, **over):
        today = timezone.localdate()
        data = {'name': '30 km no mês', 'description': 'Trilhas', 'metric': 'distance_km', 'goal': '30',
                'starts_on': str(today - timedelta(days=1)), 'ends_on': str(today + timedelta(days=20))}
        data.update(over)
        return data

    def create(self, user=None, **over):
        self.login(user or self.leader)
        return self.client.post(self.url('challenges', self.community.pk), self.payload(**over), format='json')

    def test_lider_e_moderador_criam_membro_nao(self):
        self.assertEqual(self.create(self.leader).status_code, 201)
        res = self.create(self.mod)
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data['unit'], 'km')
        self.assertEqual(res.data['status'], 'em_andamento')
        self.assertEqual(self.create(self.member).status_code, 403)
        self.assertEqual(self.create(self.outsider).status_code, 403)

    def test_validacoes(self):
        self.assertEqual(self.create(goal='0').status_code, 400)
        self.assertEqual(self.create(metric='nada').status_code, 400)
        today = timezone.localdate()
        res = self.create(starts_on=str(today), ends_on=str(today - timedelta(days=1)))
        self.assertEqual(res.status_code, 400)

    def test_so_lider_edita_e_exclui(self):
        cid = self.create(self.mod).data['id']
        url = self.url('challenge', cid)
        self.login(self.mod)
        self.assertEqual(self.client.patch(url, {'name': 'x'}, format='json').status_code, 403)
        self.assertEqual(self.client.delete(url).status_code, 403)
        self.login(self.leader)
        self.assertEqual(self.client.patch(url, {'name': 'Novo nome'}, format='json').status_code, 200)
        self.assertEqual(self.client.patch(url, {'metric': 'hours'}, format='json').status_code, 400)
        self.assertEqual(self.client.delete(url).status_code, 204)

    def test_so_membros_veem(self):
        cid = self.create().data['id']
        self.login(self.outsider)
        self.assertEqual(self.client.get(self.url('challenges', self.community.pk)).status_code, 403)
        self.assertEqual(self.client.get(self.url('challenge', cid)).status_code, 403)
        self.assertEqual(self.client.post(self.url('challenge-join', cid)).status_code, 403)



    def test_progresso_automatico_por_trajeto_gps(self):
        cid = self.create().data['id']
        self.login(self.member)
        self.client.post(self.url('challenge-join', cid))
        trail = Trail.objects.create(
            name='T', activity_type=ActivityType.objects.get(slug='trilha'), difficulty='facil', city='BH', state='MG', max_participants=5,
            starts_at=timezone.now() + timedelta(days=2), created_by=self.leader)
        TrackRecord.objects.create(trail=trail, user=self.member, points=[], distance_km=Decimal('12.000'),
                                   started_at=timezone.now())
        detail = self.client.get(self.url('challenge', cid)).data
        self.assertEqual(Decimal(detail['my_progress']), Decimal('12.00'))
        self.assertEqual(detail['my_percent'], 40)


from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from trails.models import ActivityType, Enrollment, TrackRecord, Trail

User = get_user_model()


def make_trail(owner, **kwargs):
    data = {
        'name': 'Pico do Itacolomi',
        'description': 'Subida com vista para Ouro Preto',
        'difficulty': Trail.Difficulty.MODERATE,
        'activity_type': ActivityType.objects.get(slug='trilha'),
        'city': 'Ouro Preto',
        'state': 'MG',
        'starts_at': timezone.now() + timedelta(days=7),
        'max_participants': 10,
        'created_by': owner,
    }
    data.update(kwargs)
    return Trail.objects.create(**data)


# Hasher rápido só nos testes (o padrão é lento de propósito).
@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class BaseTrailTest(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user('guia', password='senha-forte-123')
        self.user = User.objects.create_user('ana', password='senha-forte-123', first_name='Ana')
        self.other = User.objects.create_user('beto', password='senha-forte-123')
        self.list_url = reverse('trails:list-create')

    def detail_url(self, trail):
        return reverse('trails:detail', args=[trail.pk])

    def enroll_url(self, trail):
        return reverse('trails:enroll', args=[trail.pk])

    def tracks_url(self, trail):
        return reverse('trails:tracks', args=[trail.pk])


class CreateTrailTests(BaseTrailTest):
    def payload(self, **overrides):
        data = {
            'name': 'Serra do Cipó',
            'activity_type': 'trilha',
            'difficulty': 'facil',
            'city': 'Santana do Riacho',
            'state': 'mg',
            'starts_at': (timezone.now() + timedelta(days=3)).isoformat(),
            'max_participants': 15,
        }
        data.update(overrides)
        return data

    def test_cria_trilha_autenticado(self):
        self.client.force_authenticate(self.owner)
        res = self.client.post(self.list_url, self.payload(), format='json')

        self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)
        self.assertEqual(res.data['state'], 'MG')
        self.assertEqual(res.data['created_by']['id'], self.owner.id)
        self.assertEqual(res.data['enrolled_count'], 0)
        self.assertEqual(res.data['spots_left'], 15)
        self.assertEqual(Trail.objects.count(), 1)

    def test_nao_cria_sem_login(self):
        res = self.client.post(self.list_url, self.payload(), format='json')
        self.assertIn(res.status_code, (401, 403))
        self.assertEqual(Trail.objects.count(), 0)

    def test_valida_campos_obrigatorios(self):
        self.client.force_authenticate(self.owner)
        res = self.client.post(self.list_url, {}, format='json')
        self.assertEqual(res.status_code, 400)
        for field in ('name', 'difficulty', 'city', 'state', 'starts_at', 'max_participants'):
            self.assertIn(field, res.data)

    def test_rejeita_dificuldade_invalida(self):
        self.client.force_authenticate(self.owner)
        res = self.client.post(self.list_url, self.payload(difficulty='extrema'), format='json')
        self.assertEqual(res.status_code, 400)
        self.assertIn('difficulty', res.data)

    def test_rejeita_data_no_passado(self):
        self.client.force_authenticate(self.owner)
        past = (timezone.now() - timedelta(days=1)).isoformat()
        res = self.client.post(self.list_url, self.payload(starts_at=past), format='json')
        self.assertEqual(res.status_code, 400)
        self.assertIn('starts_at', res.data)

    def test_rejeita_vagas_zero(self):
        self.client.force_authenticate(self.owner)
        res = self.client.post(self.list_url, self.payload(max_participants=0), format='json')
        self.assertEqual(res.status_code, 400)

    def test_rejeita_estado_invalido(self):
        self.client.force_authenticate(self.owner)
        res = self.client.post(self.list_url, self.payload(state='Minas'), format='json')
        self.assertEqual(res.status_code, 400)

    def test_exige_latitude_e_longitude_juntas(self):
        self.client.force_authenticate(self.owner)
        res = self.client.post(self.list_url, self.payload(latitude='-20.39'), format='json')
        self.assertEqual(res.status_code, 400)

    def test_ignora_created_by_enviado_pelo_cliente(self):
        self.client.force_authenticate(self.owner)
        res = self.client.post(
            self.list_url, self.payload(created_by=self.other.id), format='json'
        )
        self.assertEqual(res.status_code, 201)
        self.assertEqual(Trail.objects.get().created_by, self.owner)


class ListTrailTests(BaseTrailTest):
    def setUp(self):
        super().setUp()
        self.facil = make_trail(self.owner, name='Lagoa', difficulty='facil',
                                city='Belo Horizonte', state='MG')
        self.dificil = make_trail(self.owner, name='Pico da Bandeira', difficulty='dificil',
                                  city='Alto Caparaó', state='MG')
        self.rj = make_trail(self.owner, name='Pedra da Gávea', difficulty='dificil',
                             city='Rio de Janeiro', state='RJ')
        self.passada = make_trail(self.owner, name='Antiga', difficulty='facil',
                                  starts_at=timezone.now() - timedelta(days=2))

    def names(self, res):
        return {t['name'] for t in res.data['results']}

    def test_lista_publica_e_paginada(self):
        res = self.client.get(self.list_url)
        self.assertEqual(res.status_code, 200)
        self.assertIn('count', res.data)
        self.assertIn('results', res.data)

    def test_esconde_trilhas_passadas_por_padrao(self):
        res = self.client.get(self.list_url)
        self.assertEqual(self.names(res), {'Lagoa', 'Pico da Bandeira', 'Pedra da Gávea'})

    def test_include_past_mostra_passadas(self):
        res = self.client.get(self.list_url, {'include_past': 'true'})
        self.assertIn('Antiga', self.names(res))

    def test_filtra_por_dificuldade(self):
        res = self.client.get(self.list_url, {'difficulty': 'dificil'})
        self.assertEqual(self.names(res), {'Pico da Bandeira', 'Pedra da Gávea'})

    def test_filtra_por_varias_dificuldades(self):
        res = self.client.get(self.list_url, {'difficulty': 'facil,dificil'})
        self.assertEqual(len(res.data['results']), 3)

    def test_dificuldade_invalida_retorna_400(self):
        res = self.client.get(self.list_url, {'difficulty': 'extrema'})
        self.assertEqual(res.status_code, 400)

    def test_filtra_por_localizacao_cidade(self):
        res = self.client.get(self.list_url, {'location': 'rio de'})
        self.assertEqual(self.names(res), {'Pedra da Gávea'})

    def test_filtra_por_localizacao_estado(self):
        res = self.client.get(self.list_url, {'location': 'mg'})
        self.assertEqual(self.names(res), {'Lagoa', 'Pico da Bandeira'})

    def test_combina_filtros(self):
        res = self.client.get(self.list_url, {'difficulty': 'dificil', 'state': 'MG'})
        self.assertEqual(self.names(res), {'Pico da Bandeira'})

    def test_busca_por_nome(self):
        res = self.client.get(self.list_url, {'search': 'pico'})
        self.assertEqual(self.names(res), {'Pico da Bandeira'})

    def test_conta_inscritos_na_listagem(self):
        Enrollment.objects.create(trail=self.facil, user=self.user)
        Enrollment.objects.create(trail=self.facil, user=self.other,
                                  status=Enrollment.Status.CANCELLED)
        res = self.client.get(self.list_url, {'search': 'Lagoa'})
        item = res.data['results'][0]
        self.assertEqual(item['enrolled_count'], 1)
        self.assertEqual(item['spots_left'], 9)


class DetailTrailTests(BaseTrailTest):
    def test_detalhe_publico(self):
        trail = make_trail(self.owner)
        res = self.client.get(self.detail_url(trail))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['name'], trail.name)
        self.assertEqual(res.data['participants'], [])
        self.assertFalse(res.data['is_enrolled'])

    def test_detalhe_mostra_participantes_e_is_enrolled(self):
        trail = make_trail(self.owner)
        Enrollment.objects.create(trail=trail, user=self.user)
        self.client.force_authenticate(self.user)
        res = self.client.get(self.detail_url(trail))
        self.assertTrue(res.data['is_enrolled'])
        # Participante comum não vê a lista de inscritos.
        self.assertEqual(res.data['participants'], [])
        self.client.force_authenticate(self.owner)
        res = self.client.get(self.detail_url(trail))
        self.assertTrue(res.data['is_guide'])
        self.assertEqual([p['name'] for p in res.data['participants']], ['Ana'])

    def test_detalhe_inexistente_404(self):
        res = self.client.get(reverse('trails:detail', args=[999]))
        self.assertEqual(res.status_code, 404)


class EditDeleteTrailTests(BaseTrailTest):
    def test_guia_edita_a_propria_trilha(self):
        trail = make_trail(self.owner)
        self.client.force_authenticate(self.owner)
        res = self.client.patch(self.detail_url(trail), {'name': 'Novo nome'}, format='json')
        self.assertEqual(res.status_code, 200)
        trail.refresh_from_db()
        self.assertEqual(trail.name, 'Novo nome')

    def test_outro_usuario_nao_edita_nem_exclui(self):
        trail = make_trail(self.owner)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.patch(self.detail_url(trail), {'name': 'x'}, format='json').status_code, 403)
        self.assertEqual(self.client.delete(self.detail_url(trail)).status_code, 403)
        self.assertTrue(Trail.objects.filter(pk=trail.pk).exists())

    def test_sem_login_nao_edita(self):
        trail = make_trail(self.owner)
        res = self.client.patch(self.detail_url(trail), {'name': 'x'}, format='json')
        self.assertEqual(res.status_code, 403)

    def test_guia_exclui(self):
        trail = make_trail(self.owner)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.delete(self.detail_url(trail)).status_code, 204)
        self.assertFalse(Trail.objects.filter(pk=trail.pk).exists())

    def test_nao_reduz_vagas_abaixo_dos_inscritos(self):
        trail = make_trail(self.owner)
        Enrollment.objects.create(trail=trail, user=self.user)
        Enrollment.objects.create(trail=trail, user=self.other)
        self.client.force_authenticate(self.owner)
        res = self.client.patch(self.detail_url(trail), {'max_participants': 1}, format='json')
        self.assertEqual(res.status_code, 400)


class MyListsTests(BaseTrailTest):
    def test_minhas_inscricoes(self):
        trail = make_trail(self.owner)
        Enrollment.objects.create(trail=trail, user=self.user)
        self.client.force_authenticate(self.user)
        res = self.client.get(reverse('trails:my-enrollments'))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['count'], 1)
        self.assertEqual(res.data['results'][0]['trail']['id'], trail.pk)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(reverse('trails:my-enrollments')).data['count'], 0)

    def test_minhas_trilhas(self):
        make_trail(self.owner)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get(reverse('trails:my-trails')).data['count'], 1)
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.get(reverse('trails:my-trails')).data['count'], 0)

    def test_listas_exigem_login(self):
        self.assertEqual(self.client.get(reverse('trails:my-trails')).status_code, 403)
        self.assertEqual(self.client.get(reverse('trails:my-enrollments')).status_code, 403)


class EnrollTests(BaseTrailTest):
    def test_inscreve_com_sucesso(self):
        trail = make_trail(self.owner)
        self.client.force_authenticate(self.user)
        res = self.client.post(self.enroll_url(trail))
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data['status'], 'ativa')
        self.assertTrue(Enrollment.objects.filter(trail=trail, user=self.user).exists())

    def test_inscricao_exige_login(self):
        trail = make_trail(self.owner)
        res = self.client.post(self.enroll_url(trail))
        self.assertIn(res.status_code, (401, 403))

    def test_nao_inscreve_duas_vezes(self):
        trail = make_trail(self.owner)
        self.client.force_authenticate(self.user)
        self.client.post(self.enroll_url(trail))
        res = self.client.post(self.enroll_url(trail))
        self.assertEqual(res.status_code, 409)
        self.assertEqual(Enrollment.objects.count(), 1)

    def test_nao_inscreve_sem_vagas(self):
        trail = make_trail(self.owner, max_participants=1)
        Enrollment.objects.create(trail=trail, user=self.other)
        self.client.force_authenticate(self.user)
        res = self.client.post(self.enroll_url(trail))
        self.assertEqual(res.status_code, 409)

    def test_vaga_cancelada_libera_lugar(self):
        trail = make_trail(self.owner, max_participants=1)
        Enrollment.objects.create(trail=trail, user=self.other,
                                  status=Enrollment.Status.CANCELLED)
        self.client.force_authenticate(self.user)
        res = self.client.post(self.enroll_url(trail))
        self.assertEqual(res.status_code, 201)

    def test_nao_inscreve_em_trilha_passada(self):
        trail = make_trail(self.owner, starts_at=timezone.now() - timedelta(hours=1))
        self.client.force_authenticate(self.user)
        res = self.client.post(self.enroll_url(trail))
        self.assertEqual(res.status_code, 400)

    def test_trilha_inexistente_404(self):
        self.client.force_authenticate(self.user)
        res = self.client.post(reverse('trails:enroll', args=[999]))
        self.assertEqual(res.status_code, 404)


class CancelEnrollmentTests(BaseTrailTest):
    def test_cancela_inscricao(self):
        trail = make_trail(self.owner)
        Enrollment.objects.create(trail=trail, user=self.user)
        self.client.force_authenticate(self.user)
        res = self.client.delete(self.enroll_url(trail))
        self.assertEqual(res.status_code, 204)
        enrollment = Enrollment.objects.get(trail=trail, user=self.user)
        self.assertEqual(enrollment.status, 'cancelada')
        self.assertIsNotNone(enrollment.cancelled_at)

    def test_cancelar_sem_inscricao_404(self):
        trail = make_trail(self.owner)
        self.client.force_authenticate(self.user)
        res = self.client.delete(self.enroll_url(trail))
        self.assertEqual(res.status_code, 404)

    def test_nao_cancela_inscricao_de_outro(self):
        trail = make_trail(self.owner)
        Enrollment.objects.create(trail=trail, user=self.other)
        self.client.force_authenticate(self.user)
        res = self.client.delete(self.enroll_url(trail))
        self.assertEqual(res.status_code, 404)
        self.assertEqual(Enrollment.objects.get(user=self.other).status, 'ativa')

    def test_reinscreve_depois_de_cancelar(self):
        trail = make_trail(self.owner)
        self.client.force_authenticate(self.user)
        self.client.post(self.enroll_url(trail))
        self.client.delete(self.enroll_url(trail))
        res = self.client.post(self.enroll_url(trail))
        self.assertEqual(res.status_code, 201)
        self.assertEqual(Enrollment.objects.count(), 1)
        self.assertEqual(Enrollment.objects.get().status, 'ativa')

    def test_nao_cancela_depois_que_comecou(self):
        trail = make_trail(self.owner, starts_at=timezone.now() - timedelta(hours=1))
        Enrollment.objects.create(trail=trail, user=self.user)
        self.client.force_authenticate(self.user)
        res = self.client.delete(self.enroll_url(trail))
        self.assertEqual(res.status_code, 400)


class TrackTests(BaseTrailTest):
    # ~1,11 km entre cada ponto (0,01 grau de latitude)
    POINTS = [
        {'lat': -20.40, 'lng': -43.50, 'timestamp': '2026-12-01T08:00:00Z'},
        {'lat': -20.39, 'lng': -43.50, 'timestamp': '2026-12-01T08:15:00Z'},
        {'lat': -20.38, 'lng': -43.50, 'timestamp': '2026-12-01T08:30:00Z'},
    ]

    def setUp(self):
        super().setUp()
        self.trail = make_trail(self.owner)
        Enrollment.objects.create(trail=self.trail, user=self.user)

    def test_registra_trajeto_e_calcula_distancia(self):
        self.client.force_authenticate(self.user)
        res = self.client.post(self.tracks_url(self.trail), {'points': self.POINTS}, format='json')
        self.assertEqual(res.status_code, 201, res.data)
        self.assertAlmostEqual(float(res.data['distance_km']), 2.224, places=2)
        self.assertIsNotNone(res.data['started_at'])
        self.assertIsNotNone(res.data['finished_at'])

    def test_nao_inscrito_nao_registra(self):
        self.client.force_authenticate(self.other)
        res = self.client.post(self.tracks_url(self.trail), {'points': self.POINTS}, format='json')
        self.assertEqual(res.status_code, 403)
        self.assertEqual(TrackRecord.objects.count(), 0)

    def test_exige_ao_menos_dois_pontos(self):
        self.client.force_authenticate(self.user)
        res = self.client.post(
            self.tracks_url(self.trail), {'points': self.POINTS[:1]}, format='json'
        )
        self.assertEqual(res.status_code, 400)

    def test_rejeita_coordenada_invalida(self):
        self.client.force_authenticate(self.user)
        points = [{'lat': 200, 'lng': 0}, {'lat': 0, 'lng': 0}]
        res = self.client.post(self.tracks_url(self.trail), {'points': points}, format='json')
        self.assertEqual(res.status_code, 400)

    def test_lista_apenas_trajetos_do_proprio_usuario(self):
        Enrollment.objects.create(trail=self.trail, user=self.other)
        self.client.force_authenticate(self.other)
        self.client.post(self.tracks_url(self.trail), {'points': self.POINTS}, format='json')

        self.client.force_authenticate(self.user)
        self.client.post(self.tracks_url(self.trail), {'points': self.POINTS}, format='json')
        res = self.client.get(self.tracks_url(self.trail))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['count'], 1)
        self.assertEqual(res.data['results'][0]['user']['id'], self.user.id)

    def test_trajetos_exigem_login(self):
        res = self.client.get(self.tracks_url(self.trail))
        self.assertIn(res.status_code, (401, 403))

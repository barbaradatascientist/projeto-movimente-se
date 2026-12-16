from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from communities.models import Community, Membership
from core.testing import BaseAPITest, make_trail
from trails.models import ActivityType


class TypeAndFilterTests(BaseAPITest):
    def setUp(self):
        self.guia = self.make_user('Guia')
        self.fora = self.make_user('Fora')
        self.url = reverse('trails:list-create')

    def payload(self, **over):
        data = {'name': 'Algo', 'activity_type': 'corrida', 'difficulty': 'facil', 'city': 'BH', 'state': 'MG',
                'starts_at': (timezone.now() + timedelta(days=3)).isoformat(), 'max_participants': 5}
        data.update(over)
        return data

    def test_categorias_padrao_existem_e_sao_listadas(self):
        slugs = [t['slug'] for t in self.client.get(reverse('trails:activity-types')).data]
        for s in ['ciclismo', 'trilha', 'caminhada', 'corrida', 'volei', 'futebol', 'basquete', 'yoga',
                  'academia-ao-ar-livre', 'outros']:
            self.assertIn(s, slugs)

    def test_nova_categoria_funciona_sem_mudar_codigo(self):
        ActivityType.objects.create(slug='surf', name='Surf', order=50)
        self.login(self.guia)
        self.assertEqual(self.client.post(self.url, self.payload(activity_type='surf'), format='json').status_code, 201)
        self.assertEqual(self.client.get(self.url + '?activity_type=surf').data['count'], 1)

    def test_tipo_obrigatorio_e_invalido(self):
        self.login(self.guia)
        data = self.payload(); del data['activity_type']
        self.assertEqual(self.client.post(self.url, data, format='json').status_code, 400)
        self.assertEqual(self.client.post(self.url, self.payload(activity_type='nada'), format='json').status_code, 400)

    def test_outros_exige_nome_e_usa_como_rotulo(self):
        self.login(self.guia)
        self.assertEqual(self.client.post(self.url, self.payload(activity_type='outros'), format='json').status_code, 400)
        res = self.client.post(self.url, self.payload(activity_type='outros', custom_type_name='  Slackline '), format='json')
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data['activity_label'], 'Slackline')
        # nome livre é descartado quando o tipo não é "Outros"
        res2 = self.client.post(self.url, self.payload(custom_type_name='ignorado'), format='json')
        self.assertEqual((res2.data['custom_type_name'], res2.data['activity_label']), ('', 'Corrida'))

    def test_filtros_combinados(self):
        make_trail(self.guia, name='Trilha BH', activity_type=ActivityType.objects.get(slug='trilha'))
        make_trail(self.guia, name='Corrida BH', activity_type=ActivityType.objects.get(slug='corrida'))
        make_trail(self.guia, name='Trilha Ouro Preto', city='Ouro Preto')
        make_trail(self.guia, name='Trilha SP', city='São Paulo', state='SP')
        names = lambda q: sorted(t['name'] for t in self.client.get(self.url + q).data['results'])
        self.assertEqual(names('?activity_type=trilha&city=Belo Horizonte&state=MG'), ['Trilha BH'])
        self.assertEqual(names('?activity_type=trilha&state=MG'), ['Trilha BH', 'Trilha Ouro Preto'])
        self.assertEqual(names('?activity_type=trilha,corrida&state=MG'), ['Corrida BH', 'Trilha BH', 'Trilha Ouro Preto'])
        self.assertEqual(names('?state=SP'), ['Trilha SP'])
        self.assertEqual(len(names('')), 4)
        self.assertEqual(self.client.get(self.url + '?activity_type=nada').status_code, 400)

    def test_filtros_respeitam_visibilidade(self):
        com = Community.objects.create(name='Clube', created_by=self.guia)
        Membership.objects.create(community=com, user=self.guia, role='leader')
        make_trail(self.guia, name='Secreta', visibility='comunidade', community=com)
        self.assertEqual(self.client.get(self.url + '?activity_type=trilha').data['count'], 0)   # anônimo
        self.login(self.fora)
        self.assertEqual(self.client.get(self.url + '?activity_type=trilha&city=Belo Horizonte').data['count'], 0)
        opts = self.client.get(reverse('trails:filter-options')).data
        self.assertEqual(opts['cities'], [])
        self.login(self.guia)
        self.assertEqual(self.client.get(self.url + '?activity_type=trilha').data['count'], 1)

    def test_opcoes_de_filtro_vem_dos_dados_reais(self):
        make_trail(self.guia, city='Ouro Preto')
        make_trail(self.guia, city='Santos', state='SP', activity_type=ActivityType.objects.get(slug='yoga'))
        opts = self.client.get(reverse('trails:filter-options')).data
        self.assertEqual(opts['states'], ['MG', 'SP'])
        self.assertIn({'state': 'SP', 'city': 'Santos'}, opts['cities'])
        self.assertEqual(sorted(opts['used_activity_types']), ['trilha', 'yoga'])

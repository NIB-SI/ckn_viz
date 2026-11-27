import os
import json
import itertools
import networkx as nx

from flask import Flask, flash, g, redirect, render_template, request, session
from flask import Blueprint

import redis

from flask_cors import CORS, cross_origin

try:
    from . import utils
except ImportError:
    import utils

from flask_session import Session
sess = Session()

BASEDIR = os.path.dirname(__file__)
# CKN v2.1 (CKN v2 with PSS of 2026-10, in the format of the PSS downloads, MapMan from GoMapMan 2), from
# skm.nib.si/downloads/ckn
CKN_PATH = os.path.join(BASEDIR, 'data/AtCKN-v2.1-2026.10.tsv')
ANNOTATIONS_PATH = os.path.join(BASEDIR, 'data/AtCKN-v2.1-2026.10_node-annot.tsv')

NODE_DRAW_LIMIT = 25
EDGE_DRAW_LIMIT = 1000

ckn = utils.CKN(CKN_PATH, ANNOTATIONS_PATH, force=True)
print(ckn.graph.num_vertices(), ckn.graph.num_edges())

bp = Blueprint('bp', __name__,
               url_prefix='/ckn',
               static_folder='static/')

@bp.route('/get_node_data', methods=['GET', 'POST'])
def node_data():
    return ckn.node_search_data

@bp.route('/search', methods=['GET', 'POST'])
def search():
    try:
        data = request.get_json(force=False)
        query_nodes = set([int(x) for x in data.get('nodes')])
        limit_ranks = data.get('limit_ranks')
        limit_tissues = data.get('limit_tissues')
        limit_nodes = data.get('limit_nodes')
    except Exception as e:
        return {'error': 'Invalid query data'}

    # print("limit_ranks:", limit_ranks, "\tlimit_tissues:", limit_tissues)

    if len(query_nodes) == 0:
        return {'error': 'Invalid query data'}

    subgraph = ckn.extract_query(query_nodes, limit_ranks=limit_ranks, limit_tissues=limit_tissues)
    if subgraph.num_vertices() == 0:
        return {'error': 'No result'}

    try:
        limit_nodes =  int(limit_nodes)
    except Exception:
        limit_nodes = NODE_DRAW_LIMIT

    # print(subgraph.num_vertices(), subgraph.num_edges())
    json_data = utils.graph2json(subgraph, query_nodes=query_nodes, node_limit=limit_nodes, edge_limit=EDGE_DRAW_LIMIT)

    return json.dumps(json_data)

#   AT1G07530
@bp.route('/expand', methods=['GET', 'POST'])
def expand():
    try:
        data = request.get_json(force=False)
        query_nodes = set(data.get('nodes'))
        all_nodes = set(data.get('all_nodes'))
        limit_ranks = data.get('limit_ranks')
        limit_tissues = data.get('limit_tissues')
        limit_nodes = data.get('limit_nodes')
    except Exception as e:
        return {'error': 'Invalid query data'}

    # potential edges are on the second level and may link to the existing graph
    subgraph = ckn.expand_nodes(list(query_nodes), all_nodes, limit_ranks=limit_ranks, limit_tissues=limit_tissues)

    # # write potential edges in JSON
    # elist = []
    # for fr, to, attrs in potentialEdges:
    #     e = {**attrs, **utils.edge_style(attrs)}
    #     e['from'] = fr
    #     e['to'] = to
    #     elist.append(e)

    try:
        limit_nodes =  int(limit_nodes)
    except Exception:
        limit_nodes = NODE_DRAW_LIMIT

    json_data = utils.graph2json(subgraph, node_limit=limit_nodes, edge_limit=EDGE_DRAW_LIMIT)
    # json_data['network']['potential_edges'] = elist

    # print(len(subgraph), len(potentialEdges))
    # print(potentialEdges)
    return json.dumps(json_data)

@bp.route('/')
@cross_origin()
def main():

    if '_user_id' in session:
        headers = {'Userid': session['_user_id']}
    else:
        headers = {}

    return render_template('index.html')

def create_app(test_config=None):
    # create and configure the app
    app = Flask(__name__, instance_relative_config=True)
    # web analytics: the Umami instance of skm.nib.si (no tag without a website id)
    app.config['UMAMI_SCRIPT_URL'] = os.environ.get('UMAMI_SCRIPT_URL', 'https://skm.nib.si/analytics/script.js')
    app.config['UMAMI_WEBSITE_ID'] = os.environ.get('UMAMI_WEBSITE_ID', '')
    CORS(app)

    rport = 6379
    rs = redis.Redis(host='redis', port=rport, password=os.environ.get('REDIS_PASSWORD') or None)
    try:
        rs.ping()
    except redis.exceptions.ConnectionError:
        print(f'Warning: Redis is not running on port {rport}. Not using this setting.')
    else:
        app.config.from_mapping(
            # Flask Session settings
            SESSION_TYPE='redis',
            SESSION_REDIS=redis.Redis(host='redis', port=rport, password=os.environ.get('REDIS_PASSWORD') or None)
        )
    sess.init_app(app)

    app.register_blueprint(bp)
    return app


app = create_app()

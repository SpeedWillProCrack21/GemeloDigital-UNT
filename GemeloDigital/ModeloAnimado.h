#ifndef MODELO_ANIMADO_H
#define MODELO_ANIMADO_H

#include <ufbx/ufbx.h>
#include <glm/gtc/quaternion.hpp>
#include "Objeto.h"
#include "Textura.h"

// transformacion local de un nodo: traslacion, rotacion (cuaternion) y escala
struct Pose {
    glm::vec3 t;
    glm::quat r;
    glm::vec3 s;

    glm::mat4 matriz() const {
        glm::mat4 M = glm::translate(glm::mat4(1.0f), t) * glm::mat4_cast(r);
        return glm::scale(M, s);
    }

    static Pose mezclar(const Pose& a, const Pose& b, float k) {
        Pose p;
        p.t = glm::mix(a.t, b.t, k);
        p.r = glm::slerp(a.r, b.r, k);
        p.s = glm::mix(a.s, b.s, k);
        return p;
    }
};

// Animacion ya muestreada: una pose por nodo en cada cuadro
class Clip {
public:
    string nombre;
    float duracion, fps;
    bool bucle;
    float avance;                      // m/s que recorria el personaje en la animacion original
    vector<vector<Pose>> cuadros;      // [cuadro][nodo]

    Pose muestrear(int nodo, float t) const {
        float f = t * fps;
        int n = cuadros.size();
        int a = (int)floor(f), b = a + 1;
        float k = f - a;
        if (bucle) { a = ((a % n) + n) % n; b = ((b % n) + n) % n; }
        else { a = min(max(a, 0), n - 1); b = min(max(b, 0), n - 1); }
        return Pose::mezclar(cuadros[a][nodo], cuadros[b][nodo], k);
    }
};

class ModeloAnimado {
private:
    struct Parte {
        Malla* malla;
        Material* material;
    };
    vector<Parte> partes;

    static glm::vec3 v3(ufbx_vec3 v) { return glm::vec3(v.x, v.y, v.z); }

    static glm::mat4 m4(const ufbx_matrix& m) {
        glm::mat4 r(1.0f);
        for (int c = 0; c < 4; c++) r[c] = glm::vec4(m.cols[c].x, m.cols[c].y, m.cols[c].z, c == 3 ? 1.0f : 0.0f);
        return r;
    }

    static Pose pose(const ufbx_transform& t) {
        Pose p;
        p.t = v3(t.translation);
        p.r = glm::quat((float)t.rotation.w, (float)t.rotation.x, (float)t.rotation.y, (float)t.rotation.z);
        p.s = v3(t.scale);
        return p;
    }

    static ufbx_scene* abrir(const string& ruta) {
        ufbx_load_opts op = {};
        op.target_axes = ufbx_axes_right_handed_y_up;
        op.target_unit_meters = 1.0f;     // Mixamo exporta en centimetros
        op.space_conversion = UFBX_SPACE_CONVERSION_ADJUST_TRANSFORMS;
        op.generate_missing_normals = true;
        ufbx_error err;
        ufbx_scene* s = ufbx_load_file(ruta.c_str(), &op, &err);
        if (!s) cout << "No se pudo leer " << ruta << ": " << err.description.data << endl;
        return s;
    }

    GLuint textura(ufbx_texture* t, bool srgb) {
        if (!t) return 0;
        if (t->content.size > 0) return Textura::desdeMemoria((const unsigned char*)t->content.data, (int)t->content.size, srgb);
        return Textura::cargar(t->filename.data, srgb);
    }

    void cargarMalla(ufbx_mesh* mesh) {
        ufbx_skin_deformer* skin = mesh->skin_deformers.count ? mesh->skin_deformers.data[0] : NULL;
        if (skin) {
            for (size_t c = 0; c < skin->clusters.count; c++) {
                ufbx_skin_cluster* cl = skin->clusters.data[c];
                nodoHueso.push_back(cl->bone_node->typed_id);
                inversaReposo.push_back(m4(cl->geometry_to_bone));
            }
        }

        ufbx_node* nodoMalla = mesh->instances.data[0];
        vector<uint32_t> tri(mesh->max_face_triangles * 3);
        for (size_t pi = 0; pi < mesh->material_parts.count; pi++) {
            ufbx_mesh_part& parte = mesh->material_parts.data[pi];
            if (parte.num_triangles == 0) continue;

            vector<Vertice> vertices;
            vector<PesoHueso> pesos;
            vector<unsigned int> indices;

            for (size_t f = 0; f < parte.face_indices.count; f++) {
                ufbx_face cara = mesh->faces.data[parte.face_indices.data[f]];
                uint32_t nt = ufbx_triangulate_face(tri.data(), tri.size(), mesh, cara);
                for (uint32_t k = 0; k < nt * 3; k++) {
                    uint32_t ix = tri[k];
                    Vertice v;
                    v.pos = v3(ufbx_get_vertex_vec3(&mesh->vertex_position, ix));
                    v.normal = v3(ufbx_get_vertex_vec3(&mesh->vertex_normal, ix));
                    v.uv = glm::vec2(0.0f);
                    if (mesh->vertex_uv.exists) {
                        ufbx_vec2 uv = ufbx_get_vertex_vec2(&mesh->vertex_uv, ix);
                        v.uv = glm::vec2(uv.x, 1.0f - uv.y);   // FBX tiene el origen de la textura abajo
                    }
                    altura = max(altura, (float)ufbx_transform_position(&nodoMalla->geometry_to_world, mesh->vertex_position.values.data[mesh->vertex_position.indices.data[ix]]).y);

                    PesoHueso w = { {0, 0, 0, 0}, {0, 0, 0, 0} };
                    if (skin) {
                        ufbx_skin_vertex sv = skin->vertices.data[mesh->vertex_indices.data[ix]];
                        float suma = 0;
                        for (uint32_t i = 0; i < sv.num_weights && i < 4; i++) {
                            ufbx_skin_weight sw = skin->weights.data[sv.weight_begin + i];
                            w.hueso[i] = sw.cluster_index;
                            w.peso[i] = (float)sw.weight;
                            suma += w.peso[i];
                        }
                        // los 4 pesos deben sumar 1
                        if (suma > 0) for (int i = 0; i < 4; i++) w.peso[i] /= suma;
                    }
                    indices.push_back(vertices.size());
                    vertices.push_back(v);
                    pesos.push_back(w);
                }
            }

            Material* mat = new Material("personaje");
            mat->especular = 0.15f;
            if (parte.index < mesh->materials.count) {
                ufbx_material* fm = mesh->materials.data[parte.index];
                mat->nombre = fm->name.data;
                ufbx_texture* color = fm->fbx.diffuse_color.texture ? fm->fbx.diffuse_color.texture : fm->pbr.base_color.texture;
                mat->texColor = textura(color, true);
                mat->texNormal = textura(fm->fbx.normal_map.texture, false);
                if (mat->texColor) mat->color = glm::vec3(1.0f);
            }
            Parte p = { new Malla(vertices, indices, &pesos), mat };
            partes.push_back(p);
            triangulos += parte.num_triangles;
        }
    }

public:
    vector<string> nombres;            // nodos del esqueleto
    vector<int> padre;                 // indice del nodo padre (-1 la raiz)
    vector<Pose> reposo;
    vector<int> nodoHueso;             // nodo que mueve cada hueso de la piel
    vector<glm::mat4> inversaReposo;   // lleva un vertice de la malla al espacio del hueso
    vector<Clip*> clips;
    int cadera;
    float altura;
    int triangulos;

    ModeloAnimado() {
        cadera = -1;
        altura = 0;
        triangulos = 0;
    }

    // se llama antes de cerrar GLFW, mientras el contexto sigue vivo
    void liberar() {
        for (Parte& p : partes) { delete p.malla; delete p.material; }
        for (Clip* c : clips) delete c;
        partes.clear();
        clips.clear();
    }

    int numHuesos() { return nodoHueso.size(); }

    bool cargar(const string& ruta) {
        ufbx_scene* s = abrir(ruta);
        if (!s) return false;

        // ufbx entrega los nodos con el padre siempre antes que sus hijos
        for (size_t i = 0; i < s->nodes.count; i++) {
            ufbx_node* n = s->nodes.data[i];
            nombres.push_back(n->name.data);
            padre.push_back(n->parent ? (int)n->parent->typed_id : -1);
            reposo.push_back(pose(n->local_transform));
            if (nombres.back().find("Hips") != string::npos && cadera < 0) cadera = i;
        }
        for (size_t i = 0; i < s->meshes.count; i++) cargarMalla(s->meshes.data[i]);
        ufbx_free_scene(s);

        if (numHuesos() > 80) cout << "Aviso: el modelo tiene mas de 80 huesos" << endl;
        cout << "Personaje: " << nombres.size() << " articulaciones, " << numHuesos() << " huesos con piel, "
             << triangulos << " triangulos, altura " << altura << " m" << endl;
        return !partes.empty();
    }

    // Lee una animacion (FBX sin malla) y la muestrea a 30 cuadros por segundo.
    // desde/hasta permiten quedarse con un tramo. La cadera se deja fija en x,z:
    // quien mueve al personaje por el mundo es la simulacion, no la animacion.
    Clip* cargarClip(const string& ruta, const string& nombre, bool bucle, float desde = 0, float hasta = -1) {
        ufbx_scene* s = abrir(ruta);
        if (!s || s->anim_stacks.count == 0) return NULL;
        ufbx_anim_stack* pila = s->anim_stacks.data[0];
        if (hasta < 0) hasta = (float)pila->time_end;

        Clip* c = new Clip();
        c->nombre = nombre;
        c->fps = 30.0f;
        c->bucle = bucle;
        c->duracion = hasta - desde;

        vector<ufbx_node*> nodo(nombres.size(), NULL);
        for (size_t i = 0; i < nombres.size(); i++)
            nodo[i] = ufbx_find_node_len(s, nombres[i].c_str(), nombres[i].size());

        int n = max(2, (int)(c->duracion * c->fps));
        glm::vec3 ini(0), fin(0);
        for (int f = 0; f < n; f++) {
            double t = desde + f / c->fps;
            vector<Pose> cuadro(nombres.size());
            for (size_t i = 0; i < nombres.size(); i++) {
                cuadro[i] = nodo[i] ? pose(ufbx_evaluate_transform(pila->anim, nodo[i], t)) : reposo[i];
                if ((int)i == cadera) {
                    if (f == 0) ini = cuadro[i].t;
                    fin = cuadro[i].t;
                    cuadro[i].t.x = reposo[i].t.x;
                    cuadro[i].t.z = reposo[i].t.z;
                }
            }
            c->cuadros.push_back(cuadro);
        }
        c->avance = glm::length(glm::vec2(fin.x - ini.x, fin.z - ini.z)) / c->duracion;

        // en un bucle, los ultimos cuadros se acercan al primero para que no se note el salto
        if (bucle) {
            int cierre = min(6, n / 4);
            for (int k = 0; k < cierre; k++) {
                float peso = (float)(k + 1) / (cierre + 1);
                vector<Pose>& cuadro = c->cuadros[n - cierre + k];
                for (size_t i = 0; i < cuadro.size(); i++) cuadro[i] = Pose::mezclar(cuadro[i], c->cuadros[0][i], peso);
            }
        }
        ufbx_free_scene(s);
        clips.push_back(c);
        cout << "  animacion " << nombre << ": " << c->duracion << " s, " << n << " cuadros" << endl;
        return c;
    }

    void dibujar(Shader& sh, bool conMaterial) {
        for (Parte& p : partes) {
            if (conMaterial) p.material->aplicar(sh);
            p.malla->dibujar();
        }
    }
};


// Estado de animacion de un personaje: que clip suena, en que instante,
// y la transicion con el clip anterior.
class Animador {
private:
    ModeloAnimado* modelo;
    Clip *actual, *previo;
    float t, tPrevio, mezcla;
    vector<glm::mat4> global;

public:
    vector<glm::mat4> paleta;   // matriz final de cada hueso, la que va al shader

    Animador(ModeloAnimado* m) {
        modelo = m;
        actual = previo = NULL;
        t = tPrevio = 0;
        mezcla = 1;
        global.resize(m->nombres.size());
        paleta.assign(max(1, m->numHuesos()), glm::mat4(1.0f));
    }

    Clip* clip() { return actual; }

    void poner(Clip* c, float desfase = 0) {
        if (c == actual || !c) return;
        previo = actual;
        tPrevio = t;
        actual = c;
        t = desfase;
        mezcla = previo ? 0.0f : 1.0f;
    }

    void avanzar(float dt, float ritmo = 1.0f) {
        if (!actual) return;
        t += dt * ritmo;
        if (actual->bucle) t = fmod(t, actual->duracion);
        if (previo) {
            tPrevio += dt;
            mezcla += dt / 0.25f;    // la transicion dura un cuarto de segundo
            if (mezcla >= 1.0f) { mezcla = 1.0f; previo = NULL; }
        }
    }

    // Recorre la jerarquia: global = global del padre * local.
    // Matriz de piel de cada hueso = global del hueso * inversa de reposo.
    void calcular() {
        int n = modelo->nombres.size();
        for (int i = 0; i < n; i++) {
            Pose p = actual ? actual->muestrear(i, t) : modelo->reposo[i];
            if (previo) p = Pose::mezclar(previo->muestrear(i, tPrevio), p, mezcla);
            glm::mat4 local = p.matriz();
            global[i] = modelo->padre[i] >= 0 ? global[modelo->padre[i]] * local : local;
        }
        for (int h = 0; h < modelo->numHuesos(); h++)
            paleta[h] = global[modelo->nodoHueso[h]] * modelo->inversaReposo[h];
    }
};

#endif

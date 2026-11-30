#ifndef MODELO_ANIMADO_H
#define MODELO_ANIMADO_H

#include <ufbx/ufbx.h>
#include <glm/gtc/quaternion.hpp>
#include "Objeto.h"
#include "Textura.h"
#include "Habla.h"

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

    // rotacion pura de una matriz (columnas normalizadas)
    static glm::mat3 giro(const glm::mat4& m) {
        glm::mat3 r(m);
        for (int c = 0; c < 3; c++) r[c] = glm::normalize(r[c]);
        return r;
    }

    // suavizado en el tiempo (promedio gaussiano de cada hueso): quita los golpes y temblores de la captura
    void suavizar(Clip* c, float sigma) {
        int n = c->cuadros.size(), radio = (int)ceil(sigma * 2.5f);
        vector<vector<Pose>> original = c->cuadros;
        for (int f = 0; f < n; f++)
            for (size_t i = 0; i < nombres.size(); i++) {
                glm::quat centro = original[f][i].r, suma(0, 0, 0, 0);
                glm::vec3 t(0);
                float total = 0;
                for (int d = -radio; d <= radio; d++) {
                    int g = c->bucle ? ((f + d) % n + n) % n : min(max(f + d, 0), n - 1);
                    float w = exp(-0.5f * d * d / (sigma * sigma));
                    glm::quat q = original[g][i].r;
                    if (glm::dot(q, centro) < 0) q = -q;     // q y -q son el mismo giro
                    suma = suma + q * w;
                    t += original[g][i].t * w;
                    total += w;
                }
                c->cuadros[f][i].r = glm::normalize(suma);
                c->cuadros[f][i].t = t / total;
            }
    }

    // las animaciones son de un personaje que se encorva: columna, cuello y cabeza se acercan a la postura
    // de reposo del avatar, que esta derecha. cuanto: 0 deja la animacion igual, 1 deja el tronco quieto
    void enderezar(Clip* c, float cuanto) {
        for (size_t i = 0; i < nombres.size(); i++) {
            const string& h = nombres[i];
            float k = 0;
            if (h.find("Spine") != string::npos) k = cuanto;
            else if (h.find("Neck") != string::npos) k = min(1.0f, cuanto * 1.15f);
            else if (h.find("Head") != string::npos && h.find("Top") == string::npos) k = cuanto;
            else if (h.find("Shoulder") != string::npos) k = cuanto * 0.6f;     // hombros menos caidos
            if (k <= 0) continue;
            for (vector<Pose>& cuadro : c->cuadros) cuadro[i].r = glm::slerp(cuadro[i].r, reposo[i].r, k);
        }
    }

    // angulo medio entre la vertical y la linea de la cadera al cuello (grados)
    float inclinacion(Clip* c) {
        int cuello = -1;
        for (size_t i = 0; i < nombres.size() && cuello < 0; i++) if (nombres[i].find("Neck") != string::npos) cuello = i;
        if (cadera < 0 || cuello < 0) return 0;
        float suma = 0;
        vector<glm::mat4> g(nombres.size());
        for (vector<Pose>& cuadro : c->cuadros) {
            for (size_t i = 0; i < nombres.size(); i++)
                g[i] = padre[i] >= 0 ? g[padre[i]] * cuadro[i].matriz() : cuadro[i].matriz();
            glm::vec3 d = glm::normalize(glm::vec3(g[cuello][3]) - glm::vec3(g[cadera][3]));
            suma += glm::degrees(acos(glm::clamp(d.y, -1.0f, 1.0f)));
        }
        return suma / c->cuadros.size();
    }

    // lo que aun queda inclinado viene de la cadera: se gira el primer hueso de la columna para que la linea
    // de la cadera al cuello se acerque a la que tiene el avatar en reposo
    void levantarTronco(Clip* c, float cuanto) {
        int cuello = -1, columna = -1;
        for (size_t i = 0; i < nombres.size(); i++) {
            if (cuello < 0 && nombres[i].find("Neck") != string::npos) cuello = i;
            if (columna < 0 && nombres[i].find("Spine") != string::npos) columna = i;
        }
        if (cadera < 0 || cuello < 0 || columna < 0 || cuanto <= 0) return;
        glm::vec3 derecho = glm::normalize(glm::vec3(globalReposo[cuello][3]) - glm::vec3(globalReposo[cadera][3]));
        vector<glm::mat4> g(nombres.size());
        for (vector<Pose>& cuadro : c->cuadros) {
            for (size_t i = 0; i < nombres.size(); i++)
                g[i] = padre[i] >= 0 ? g[padre[i]] * cuadro[i].matriz() : cuadro[i].matriz();
            glm::vec3 d = glm::normalize(glm::vec3(g[cuello][3]) - glm::vec3(g[cadera][3]));
            glm::vec3 eje = glm::cross(d, derecho);
            float ang = acos(glm::clamp(glm::dot(d, derecho), -1.0f, 1.0f));
            if (glm::length(eje) < 1e-5f) continue;
            glm::quat enMundo = glm::angleAxis(ang * cuanto, glm::normalize(eje));
            glm::quat qp = glm::quat_cast(giro(g[padre[columna]]));
            cuadro[columna].r = glm::normalize(glm::conjugate(qp) * enMundo * qp * cuadro[columna].r);
        }
    }

    int buscar(const string& n) {
        for (size_t i = 0; i < nombres.size(); i++) if (nombres[i] == n) return i;
        return -1;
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
                else if (fm->fbx.diffuse_color.has_value) mat->color = v3(fm->fbx.diffuse_color.value_vec3);   // manos modeladas: color de piel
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
    vector<glm::mat4> globalReposo;    // cada nodo en el espacio del modelo, en reposo
    vector<int> nodoHueso;             // nodo que mueve cada hueso de la piel
    vector<glm::mat4> inversaReposo;   // lleva un vertice de la malla al espacio del hueso
    vector<Clip*> clips;
    int cadera;
    float altura;
    int triangulos;

    // boca (avatares escaneados): mandibula y comisuras; -1 si el modelo no las tiene
    int mandibula, comisura[2];
    glm::vec3 ejeMandibula;            // eje lateral de la cara visto desde la mandibula
    glm::vec3 afuera[2], adelante;     // direcciones de la cara vistas desde la cabeza

    ModeloAnimado() {
        cadera = -1;
        altura = 0;
        triangulos = 0;
        mandibula = comisura[0] = comisura[1] = -1;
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
            globalReposo.push_back(m4(n->node_to_world));
            if (nombres.back().find("Hips") != string::npos && cadera < 0) cadera = i;
        }
        for (size_t i = 0; i < s->meshes.count; i++) cargarMalla(s->meshes.data[i]);
        ufbx_free_scene(s);

        // la cara mira hacia +Z del modelo y su izquierda es +X (convencion de Mixamo)
        mandibula = buscar("Mandibula");
        comisura[0] = buscar("ComisuraIzq");
        comisura[1] = buscar("ComisuraDer");
        if (mandibula >= 0) ejeMandibula = glm::transpose(giro(globalReposo[mandibula])) * glm::vec3(1, 0, 0);
        if (comisura[0] >= 0) {
            glm::mat3 cabeza = glm::transpose(giro(globalReposo[padre[comisura[0]]]));
            afuera[0] = cabeza * glm::vec3(1, 0, 0);
            afuera[1] = cabeza * glm::vec3(-1, 0, 0);
            adelante = cabeza * glm::vec3(0, 0, 1);
        }

        if (numHuesos() > 80) cout << "Aviso: el modelo tiene mas de 80 huesos" << endl;
        cout << "Personaje: " << nombres.size() << " articulaciones, " << numHuesos() << " huesos con piel, "
             << triangulos << " triangulos, altura " << altura << " m" << endl;
        return !partes.empty();
    }

    // Lee una animacion (FBX sin malla) y la muestrea a 30 cuadros por segundo.
    // desde/hasta permiten quedarse con un tramo. La cadera se deja fija en x,z:
    // quien mueve al personaje por el mundo es la simulacion, no la animacion.
    // Las animaciones son del personaje de Mixamo (mas alto): de cada hueso se toma solo la rotacion y el
    // largo queda el del modelo. La cadera pasa al espacio del modelo y su altura se escala por la razon
    // entre las alturas de cadera, asi los pies siguen tocando el piso.
    Clip* cargarClip(const string& ruta, const string& nombre, bool bucle, float desde = 0, float hasta = -1,
                     float erguir = 0, float sigma = 1.0f, bool sinGiro = false) {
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

        // padre de la cadera en la animacion y en el modelo (en el avatar es el nodo "Armature")
        glm::mat4 padreClip(1.0f), invPadreModelo(1.0f);
        glm::vec3 caderaModelo(0.0f);
        float k = 1.0f;
        ufbx_node* nc = cadera >= 0 ? nodo[cadera] : NULL;
        if (nc) {
            if (nc->parent) padreClip = m4(nc->parent->node_to_world);
            if (padre[cadera] >= 0) invPadreModelo = glm::inverse(globalReposo[padre[cadera]]);
            caderaModelo = glm::vec3(globalReposo[cadera][3]);
            float yClip = (float)nc->node_to_world.cols[3].y;
            if (yClip > 0.01f) k = caderaModelo.y / yClip;
        }

        int n = max(2, (int)(c->duracion * c->fps));
        glm::vec3 ini(0), fin(0);
        for (int f = 0; f < n; f++) {
            double t = desde + f / c->fps;
            vector<Pose> cuadro(nombres.size());
            for (size_t i = 0; i < nombres.size(); i++) {
                cuadro[i] = reposo[i];
                if (!nodo[i]) continue;
                Pose a = pose(ufbx_evaluate_transform(pila->anim, nodo[i], t));
                if ((int)i != cadera) {
                    cuadro[i].r = a.r;
                    continue;
                }
                // cadera: posicion y giro en el espacio del modelo, la altura escalada
                glm::mat4 G = padreClip * glm::translate(glm::mat4(1.0f), a.t) * glm::mat4_cast(a.r);
                glm::vec3 p = glm::vec3(G[3]) * k;
                if (f == 0) ini = p;
                fin = p;
                p.x = caderaModelo.x;
                p.z = caderaModelo.z;
                // el rumbo lo pone la simulacion: al clip de giro se le quita lo que rota la cadera sobre la
                // vertical (si no, el cuerpo gira dos veces y salta al repetirse)
                glm::mat3 R = giro(G);
                if (sinGiro) {
                    glm::quat q = glm::quat_cast(R * glm::transpose(giro(globalReposo[cadera])));
                    glm::quat vertical = glm::normalize(glm::quat(q.w, 0, q.y, 0));
                    R = glm::mat3_cast(glm::conjugate(vertical)) * R;
                }
                glm::mat4 L = invPadreModelo * glm::translate(glm::mat4(1.0f), p) * glm::mat4(R);
                cuadro[i].t = glm::vec3(L[3]);
                cuadro[i].r = glm::normalize(glm::quat_cast(giro(L)));
            }
            c->cuadros.push_back(cuadro);
        }
        c->avance = glm::length(glm::vec2(fin.x - ini.x, fin.z - ini.z)) / c->duracion;

        // en un bucle, los ultimos cuadros se acercan al primero para que no se note el salto
        if (bucle) {
            int cierre = min(12, n / 3);
            for (int k = 0; k < cierre; k++) {
                float peso = glm::smoothstep(0.0f, 1.0f, (float)(k + 1) / (cierre + 1));
                vector<Pose>& cuadro = c->cuadros[n - cierre + k];
                for (size_t i = 0; i < cuadro.size(); i++) cuadro[i] = Pose::mezclar(cuadro[i], c->cuadros[0][i], peso);
            }
        }
        ufbx_free_scene(s);
        float antes = inclinacion(c);
        enderezar(c, erguir);
        levantarTronco(c, erguir);
        suavizar(c, sigma);
        clips.push_back(c);
        cout << "  animacion " << nombre << ": " << c->duracion << " s, " << n << " cuadros, tronco inclinado "
             << antes << " -> " << inclinacion(c) << " grados" << endl;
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
    Habla habla;                // visemas de la boca
    float rapidez;              // velocidad filtrada, para elegir la animacion sin saltos
    float ritmo;                // ritmo filtrado del clip

    Animador(ModeloAnimado* m) {
        modelo = m;
        actual = previo = NULL;
        t = tPrevio = 0;
        mezcla = 1;
        rapidez = 0;
        ritmo = 1;
        global.resize(m->nombres.size());
        paleta.assign(max(1, m->numHuesos()), glm::mat4(1.0f));
    }

    Clip* clip() { return actual; }

    void poner(Clip* c, float desfase = 0) {
        if (c == actual || !c) return;
        previo = actual;
        tPrevio = t;
        // entre caminar y correr se conserva la fase del paso, asi no cambia de pie de golpe
        if (actual && c->avance > 0.5f && actual->avance > 0.5f) desfase = t / actual->duracion * c->duracion;
        actual = c;
        t = desfase;
        mezcla = previo ? 0.0f : 1.0f;
    }

    void avanzar(float dt, float velocidadClip = 1.0f) {
        habla.avanzar(dt);
        if (!actual) return;
        t += dt * velocidadClip;
        if (actual->bucle) t = fmod(t, actual->duracion);
        if (previo) {
            tPrevio += dt * (velocidadClip > 0 ? 1.0f : 0.0f);    // el clip que sale sigue moviendose
            mezcla += dt / 0.45f;    // duracion de la transicion
            if (mezcla >= 1.0f) { mezcla = 1.0f; previo = NULL; }
        }
    }

    // Recorre la jerarquia: global = global del padre * local.
    // Matriz de piel de cada hueso = global del hueso * inversa de reposo.
    void calcular() {
        int n = modelo->nombres.size();
        for (int i = 0; i < n; i++) {
            Pose p = actual ? actual->muestrear(i, t) : modelo->reposo[i];
            if (previo) p = Pose::mezclar(previo->muestrear(i, tPrevio), p, glm::smoothstep(0.0f, 1.0f, mezcla));
            // boca: la mandibula gira sobre el eje lateral de la cara y las comisuras se desplazan
            if (i == modelo->mandibula)
                p.r = p.r * glm::angleAxis(glm::radians(habla.mandibula), modelo->ejeMandibula);
            for (int k = 0; k < 2; k++)
                if (i == modelo->comisura[k]) p.t += modelo->afuera[k] * habla.ancho + modelo->adelante * habla.adelante;
            glm::mat4 local = p.matriz();
            global[i] = modelo->padre[i] >= 0 ? global[modelo->padre[i]] * local : local;
        }
        for (int h = 0; h < modelo->numHuesos(); h++)
            paleta[h] = global[modelo->nodoHueso[h]] * modelo->inversaReposo[h];
    }
};

#endif

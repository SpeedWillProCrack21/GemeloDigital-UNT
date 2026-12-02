#ifndef MODELO_ANIMADO_H
#define MODELO_ANIMADO_H

#include <ufbx/ufbx.h>
#include <glm/gtc/quaternion.hpp>
#include "Objeto.h"
#include "Textura.h"
#include "Habla.h"
#include <cstring>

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
    vector<float> recorrido;           // metros avanzados en cada cuadro (solo al cargar)
    Clip* rapido = NULL;               // si es caminar: el clip de carrera con el que se mezcla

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

    // posicion de cada nodo en el espacio del modelo para un cuadro
    vector<glm::vec3> posiciones(const vector<Pose>& cuadro) {
        vector<glm::mat4> g(nombres.size());
        vector<glm::vec3> p(nombres.size());
        for (size_t i = 0; i < nombres.size(); i++) {
            g[i] = padre[i] >= 0 ? g[padre[i]] * cuadro[i].matriz() : cuadro[i].matriz();
            p[i] = glm::vec3(g[i][3]);
        }
        return p;
    }

    int terminaEn(const string& fin) {
        for (size_t i = 0; i < nombres.size(); i++)
            if (nombres[i].size() >= fin.size() && nombres[i].compare(nombres[i].size() - fin.size(), fin.size(), fin) == 0) return i;
        return -1;
    }

    // busca el tramo que mejor se repite: el cuadro final debe tener la misma pose y el mismo movimiento
    // que el inicial (un ciclo completo de dos pasos)
    void recortarCiclo(Clip* c, float desdeS, float minimoS, float maximoS) {
        int n = c->cuadros.size(), a = (int)(desdeS * c->fps), mejorI = -1, mejorL = 0;
        float mejor = 1e9f;
        for (int i = a; i < n; i++)
            for (int L = (int)(minimoS * c->fps); L <= (int)(maximoS * c->fps) && i + L + 1 < n; L++) {
                float dif = 0;
                for (size_t j = 0; j < nombres.size(); j++) {
                    if (nombres[j].find("Hand") != string::npos) continue;
                    for (int k = 0; k < 2; k++)
                        dif += 1.0f - fabs(glm::dot(c->cuadros[i + k][j].r, c->cuadros[i + L + k][j].r));
                }
                if (dif < mejor) { mejor = dif; mejorI = i; mejorL = L; }
            }
        if (mejorI < 0) return;
        float metros = c->recorrido[mejorI + mejorL] - c->recorrido[mejorI];
        vector<vector<Pose>> ciclo(c->cuadros.begin() + mejorI, c->cuadros.begin() + mejorI + mejorL + 1);
        c->cuadros = ciclo;
        c->duracion = mejorL / c->fps;
        c->avance = metros / c->duracion;
    }

    // cierra el bucle repartiendo en todo el ciclo la pequena diferencia entre el final y el inicio
    // (el ultimo cuadro, que repite al primero, se quita)
    void cerrarBucle(Clip* c) {
        int L = c->cuadros.size() - 1;
        if (L < 2) return;
        vector<Pose> fin = c->cuadros[L];
        for (size_t j = 0; j < nombres.size(); j++) {
            glm::quat falta = c->cuadros[0][j].r * glm::conjugate(fin[j].r);
            if (falta.w < 0) falta = -falta;
            glm::vec3 faltaT = c->cuadros[0][j].t - fin[j].t;
            for (int f = 1; f < L; f++) {
                float k = (float)f / L;
                c->cuadros[f][j].r = glm::normalize(glm::slerp(glm::quat(1, 0, 0, 0), falta, k) * c->cuadros[f][j].r);
                c->cuadros[f][j].t += faltaT * k;
            }
        }
        c->cuadros.pop_back();
        c->duracion = L / c->fps;
    }

    // todos los ciclos de paso empiezan en el mismo momento (pie izquierdo lo mas adelante), para poder mezclarlos
    void alinearPaso(Clip* c) {
        int izq = terminaEn("LeftFoot"), der = terminaEn("RightFoot");
        if (izq < 0 || der < 0) return;
        int inicio = 0;
        float mayor = -1e9f;
        for (size_t f = 0; f < c->cuadros.size(); f++) {
            vector<glm::vec3> p = posiciones(c->cuadros[f]);
            if (p[izq].z - p[der].z > mayor) { mayor = p[izq].z - p[der].z; inicio = f; }
        }
        rotate(c->cuadros.begin(), c->cuadros.begin() + inicio, c->cuadros.end());
    }

    // quita la joroba sin tocar el movimiento: solo corrige la postura PROMEDIO de la columna y el cuello hacia
    // la del avatar en reposo; los balanceos y giros de la captura quedan completos
    void corregirPostura(Clip* c, float cuanto) {
        if (cuanto <= 0) return;
        for (size_t j = 0; j < nombres.size(); j++) {
            const string& h = nombres[j];
            if (h.find("Spine") == string::npos && h.find("Neck") == string::npos &&
                !(h.find("Head") != string::npos && h.find("Top") == string::npos)) continue;
            glm::quat base = c->cuadros[0][j].r, suma(0, 0, 0, 0);
            for (vector<Pose>& cuadro : c->cuadros)
                suma = suma + (glm::dot(cuadro[j].r, base) < 0 ? -cuadro[j].r : cuadro[j].r);
            glm::quat falta = reposo[j].r * glm::conjugate(glm::normalize(suma));
            if (falta.w < 0) falta = -falta;
            glm::quat parte = glm::slerp(glm::quat(1, 0, 0, 0), falta, cuanto);
            for (vector<Pose>& cuadro : c->cuadros) cuadro[j].r = glm::normalize(parte * cuadro[j].r);
        }
    }

    // angulo medio entre la vertical y la linea de la cadera al cuello (grados)
    float inclinacion(Clip* c) {
        int cuello = terminaEn("Neck");
        if (cadera < 0 || cuello < 0) return 0;
        float suma = 0;
        for (vector<Pose>& cuadro : c->cuadros) {
            vector<glm::vec3> p = posiciones(cuadro);
            suma += glm::degrees(acos(glm::clamp(glm::normalize(p[cuello] - p[cadera]).y, -1.0f, 1.0f)));
        }
        return suma / c->cuadros.size();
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
    // para pintar la boca abierta: centro y media anchura en el modelo en reposo, y el paso geometria -> modelo
    glm::vec3 bocaCentro = glm::vec3(0);
    float bocaAncho = 0;
    glm::mat4 geoAModelo = glm::mat4(1.0f);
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

        if (comisura[0] >= 0 && comisura[1] >= 0) {
            glm::vec3 a(globalReposo[comisura[0]][3]), b(globalReposo[comisura[1]][3]);
            bocaCentro = (a + b) * 0.5f;
            bocaAncho = 0.5f * glm::length(a - b);
            if (numHuesos() > 0) geoAModelo = globalReposo[nodoHueso[0]] * inversaReposo[0];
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
    // esPaso: de la animacion se recorta un ciclo exacto; erguir: cuanto se corrige la postura (0 a 1);
    // sinGiro: la cadera no rota sobre la vertical (el rumbo lo pone la simulacion)
    Clip* cargarClip(const string& ruta, const string& nombre, bool bucle, float erguir = 0, bool esPaso = false,
                     bool sinGiro = false) {
        ufbx_scene* s = abrir(ruta);
        if (!s || s->anim_stacks.count == 0) return NULL;
        ufbx_anim_stack* pila = s->anim_stacks.data[0];
        float desde = (float)pila->time_begin, hasta = (float)pila->time_end;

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
                if (f == 0) ini = fin = p;
                // metros recorridos hasta este cuadro
                c->recorrido.push_back((c->recorrido.empty() ? 0 : c->recorrido.back()) + glm::length(glm::vec2(p.x - fin.x, p.z - fin.z)));
                fin = p;
                p.x = caderaModelo.x;
                p.z = caderaModelo.z;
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

        if (esPaso && c->recorrido.size() == c->cuadros.size()) {
            // la carrera ya viene como ciclo; de la caminata hay que saltarse el arranque
            if (c->duracion > 1.2f) recortarCiclo(c, 0.9f, 0.85f, 1.45f);
            cerrarBucle(c);
            alinearPaso(c);
        } else if (bucle) cerrarBucle(c);
        float antes = inclinacion(c);
        corregirPostura(c, erguir);

        ufbx_free_scene(s);
        clips.push_back(c);
        cout << "  animacion " << nombre << ": " << c->duracion << " s, " << c->cuadros.size() << " cuadros, " << c->avance
             << " m/s, tronco " << antes << " -> " << inclinacion(c) << " grados" << endl;
        // revision de las animaciones: con la variable ANIM_VOLCADO se guardan las posiciones de las articulaciones
        if (getenv("ANIM_VOLCADO")) {
            FILE* v = fopen(("anim_" + nombre + ".txt").c_str(), "w");
            for (size_t f = 0; v && f < c->cuadros.size(); f++) {
                vector<glm::vec3> p = posiciones(c->cuadros[f]);
                for (size_t j = 0; j < nombres.size(); j++) fprintf(v, "%s %d %d %f %f %f\n", nombres[j].c_str(), padre[j], (int)f, p[j].x, p[j].y, p[j].z);
            }
            if (v) fclose(v);
        }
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
    float rapidez;              // velocidad filtrada, para elegir y mezclar sin saltos
    float carrera;              // 0 camina, 1 corre
    float ritmo;                // ritmo filtrado del clip
    float sentado;              // 0 de pie, 1 sentado en su carpeta escribiendo
    float reloj;
    float gesto;                // 0 sin gesticular, 1 explicando con las manos mientras habla
    float agachado;             // 0 de pie, 1 en cuclillas inclinado, levantando a alguien

    Animador(ModeloAnimado* m) {
        modelo = m;
        actual = previo = NULL;
        t = tPrevio = 0;
        mezcla = 1;
        rapidez = carrera = 0;
        sentado = reloj = gesto = agachado = 0;
        ritmo = 1;
        global.resize(m->nombres.size());
        paleta.assign(max(1, m->numHuesos()), glm::mat4(1.0f));
    }

    Clip* clip() { return actual; }

    // pose del hueso en un clip; el de caminar se mezcla con el de correr en el mismo punto del paso
    Pose pose(Clip* c, int hueso, float en) {
        Pose p = c->muestrear(hueso, en);
        if (c->rapido && carrera > 0.001f)
            p = Pose::mezclar(p, c->rapido->muestrear(hueso, en / c->duracion * c->rapido->duracion), carrera);
        return p;
    }

    // segundos de clip de caminata por segundo real para que los pies no patinen a la velocidad v
    float pasoPara(float v) {
        float zancada = actual->avance * actual->duracion;
        if (actual->rapido) zancada = glm::mix(zancada, actual->rapido->avance * actual->rapido->duracion, carrera);
        return v * actual->duracion / max(zancada, 0.1f);
    }

    void poner(Clip* c, float desfase = 0) {
        if (c == actual || !c) return;
        previo = actual;
        tPrevio = t;
        actual = c;
        t = desfase;
        mezcla = previo ? 0.0f : 1.0f;
    }

    void avanzar(float dt, float ritmo = 1.0f) {
        habla.avanzar(dt);
        reloj += dt;
        gesto += ((habla.hablando() ? 1.0f : 0.0f) - gesto) * min(1.0f, dt * 4.0f);
        if (!actual) return;
        t += dt * ritmo;
        if (actual->bucle) t = fmod(t, actual->duracion);
        if (previo) {
            tPrevio += dt * (ritmo > 0 ? 1.0f : 0.0f);    // el clip que sale sigue moviendose
            mezcla += dt / 0.4f;                           // duracion de la transicion
            if (mezcla >= 1.0f) { mezcla = 1.0f; previo = NULL; }
        }
    }

    // Recorre la jerarquia: global = global del padre * local.
    // Matriz de piel de cada hueso = global del hueso * inversa de reposo.
    void calcular() {
        int n = modelo->nombres.size();
        for (int i = 0; i < n; i++) {
            Pose p = actual ? pose(actual, i, t) : modelo->reposo[i];
            if (previo) p = Pose::mezclar(pose(previo, i, tPrevio), p, glm::smoothstep(0.0f, 1.0f, mezcla));
            // boca: la mandibula gira sobre el eje lateral de la cara y las comisuras se desplazan
            if (i == modelo->mandibula)
                p.r = p.r * glm::angleAxis(glm::radians(habla.mandibula * 1.8f), modelo->ejeMandibula);
            for (int k = 0; k < 2; k++)
                if (i == modelo->comisura[k]) p.t += (modelo->afuera[k] * habla.ancho + modelo->adelante * habla.adelante) * 1.5f;
            // sentado: muslos al frente, rodillas dobladas y brazos sobre el tablero (la mano derecha escribe)
            if ((sentado > 0.001f || gesto > 0.001f || agachado > 0.001f) && modelo->padre[i] >= 0) {
                const string& h = modelo->nombres[i];
                auto es = [&](const char* fin) { size_t l = strlen(fin); return h.size() >= l && h.compare(h.size() - l, l, fin) == 0; };
                float x = 0, y = 0, gx = 0, gy = 0;
                // al hablar: la mano derecha acompana, la izquierda apenas, y la cabeza asiente
                if (es("RightArm")) gx = -22 + 6 * sin(reloj * 2.3f);
                else if (es("RightForeArm")) { gx = -48 + 20 * sin(reloj * 3.1f); gy = 14 * sin(reloj * 2.0f); }
                else if (es("LeftForeArm")) gx = -14 + 10 * sin(reloj * 1.7f + 2.0f);
                else if (es("Head")) { gx = 4 * sin(reloj * 4.2f); gy = 7 * sin(reloj * 1.3f); }
                if (es("UpLeg")) x = -88;
                else if (es("LeftLeg") || es("RightLeg")) x = 88;
                else if (es("LeftArm") || es("RightArm")) x = -28;
                else if (es("LeftForeArm")) x = -55;
                else if (es("RightForeArm")) { x = -57 + 3 * sin(reloj * 7.0f); y = 5 * sin(reloj * 4.3f); }
                else if (es("Neck")) x = 9 + 3 * sin(reloj * 0.7f);
                // levantar a un caido: rodillas dobladas, tronco inclinado y los dos brazos hacia abajo que tiran
                float ax = 0;
                float tiron = 9.0f * sin(reloj * 3.4f);
                if (es("UpLeg")) ax = -72;
                else if (es("LeftLeg") || es("RightLeg")) ax = 104;
                else if (es("Spine")) ax = 34 + tiron * 0.6f;
                else if (es("LeftArm") || es("RightArm")) ax = -62 + tiron;
                else if (es("LeftForeArm") || es("RightForeArm")) ax = -24 - tiron;
                else if (es("Neck")) ax = 10;
                x = x * sentado + ax * agachado + gx * gesto * (1.0f - 0.7f * sentado);
                y = y * sentado + gy * gesto;
                if (x != 0 || y != 0) {
                    // el giro se pide en los ejes del modelo y se pasa a los del hueso padre
                    glm::quat qp = glm::quat_cast(glm::mat3(glm::normalize(glm::vec3(global[modelo->padre[i]][0])),
                                                            glm::normalize(glm::vec3(global[modelo->padre[i]][1])),
                                                            glm::normalize(glm::vec3(global[modelo->padre[i]][2]))));
                    glm::quat q = glm::angleAxis(glm::radians(y), glm::vec3(0, 1, 0))
                                * glm::angleAxis(glm::radians(x), glm::vec3(1, 0, 0));
                    p.r = glm::normalize(glm::conjugate(qp) * q * qp * p.r);
                }
            }
            glm::mat4 local = p.matriz();
            global[i] = modelo->padre[i] >= 0 ? global[modelo->padre[i]] * local : local;
        }
        for (int h = 0; h < modelo->numHuesos(); h++)
            paleta[h] = global[modelo->nodoHueso[h]] * modelo->inversaReposo[h];
    }
};

#endif

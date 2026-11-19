#ifndef MODELO_H
#define MODELO_H

#define CGLTF_IMPLEMENTATION
#include <cgltf/cgltf.h>
#include "Objeto.h"
#include "Textura.h"

// Carga un archivo glTF y deja cada pieza como un Objeto.
// Recorre el arbol de nodos acumulando matrices: global = global del padre * local.
class Modelo {
private:
    string carpeta;
    cgltf_data* datos;
    vector<Material*> materiales;
    Material* porDefecto;
    vector<Objeto*>* destino;
    float alturaTecho;

    GLuint textura(cgltf_texture* t, bool srgb) {
        if (!t || !t->image || !t->image->uri) return 0;
        string uri = t->image->uri;
        cgltf_decode_uri(&uri[0]);
        uri = uri.c_str();
        return Textura::cargar(carpeta + uri, srgb);
    }

    void cargarMateriales() {
        for (size_t i = 0; i < datos->materials_count; i++) {
            cgltf_material& gm = datos->materials[i];
            Material* m = new Material(gm.name ? gm.name : "material");
            if (gm.has_pbr_metallic_roughness) {
                cgltf_pbr_metallic_roughness& p = gm.pbr_metallic_roughness;
                m->color = glm::vec3(p.base_color_factor[0], p.base_color_factor[1], p.base_color_factor[2]);
                m->texColor = textura(p.base_color_texture.texture, true);
                // rugosidad alta = poco brillo
                m->especular = 0.35f * (1.0f - p.roughness_factor) + 0.05f;
            }
            m->texNormal = textura(gm.normal_texture.texture, false);
            m->texEmisiva = textura(gm.emissive_texture.texture, true);
            if (gm.alpha_mode == cgltf_alpha_mode_blend && gm.has_pbr_metallic_roughness)
                m->opacidad = gm.pbr_metallic_roughness.base_color_factor[3];
            if (m->nombre == "Vidrio" && !m->transparente()) m->opacidad = 0.25f;
            // luminarias: brillo propio = factor emisivo * intensidad
            float e = max(gm.emissive_factor[0], max(gm.emissive_factor[1], gm.emissive_factor[2]));
            if (gm.has_emissive_strength) e *= gm.emissive_strength.emissive_strength;
            m->emisivo = 0.6f * e;
            materiales.push_back(m);
        }
    }

    Malla* crearMalla(cgltf_primitive& pr) {
        cgltf_accessor *aPos = NULL, *aNor = NULL, *aUv = NULL;
        for (size_t i = 0; i < pr.attributes_count; i++) {
            cgltf_attribute& a = pr.attributes[i];
            if (a.type == cgltf_attribute_type_position) aPos = a.data;
            if (a.type == cgltf_attribute_type_normal) aNor = a.data;
            if (a.type == cgltf_attribute_type_texcoord && a.index == 0) aUv = a.data;
        }
        if (!aPos || pr.type != cgltf_primitive_type_triangles) return NULL;

        size_t n = aPos->count;
        vector<float> pos(n * 3), nor(n * 3, 0.0f), uv(n * 2, 0.0f);
        cgltf_accessor_unpack_floats(aPos, pos.data(), n * 3);
        if (aNor) cgltf_accessor_unpack_floats(aNor, nor.data(), n * 3);
        if (aUv) cgltf_accessor_unpack_floats(aUv, uv.data(), n * 2);

        vector<Vertice> vertices(n);
        for (size_t i = 0; i < n; i++) {
            vertices[i].pos = glm::vec3(pos[i * 3], pos[i * 3 + 1], pos[i * 3 + 2]);
            vertices[i].normal = glm::vec3(nor[i * 3], nor[i * 3 + 1], nor[i * 3 + 2]);
            vertices[i].uv = glm::vec2(uv[i * 2], uv[i * 2 + 1]);
        }

        vector<unsigned int> indices;
        if (pr.indices) {
            indices.resize(pr.indices->count);
            for (size_t i = 0; i < pr.indices->count; i++) indices[i] = cgltf_accessor_read_index(pr.indices, i);
        } else {
            for (size_t i = 0; i < n; i++) indices.push_back(i);
        }
        return new Malla(vertices, indices);
    }

    void recorrer(cgltf_node* nodo, const glm::mat4& globalPadre) {
        float m[16];
        cgltf_node_transform_local(nodo, m);
        glm::mat4 local = glm::make_mat4(m);
        glm::mat4 global = globalPadre * local;

        if (nodo->mesh) {
            for (size_t i = 0; i < nodo->mesh->primitives_count; i++) {
                cgltf_primitive& pr = nodo->mesh->primitives[i];
                Malla* malla = crearMalla(pr);
                if (!malla) continue;
                Material* mat = pr.material ? materiales[pr.material - datos->materials] : porDefecto;

                Objeto* o = new Objeto(nodo->name ? nodo->name : "pieza", malla, mat, glm::vec3(0), glm::vec3(1));
                o->base = global;
                // el pivote pasa al centro de la pieza para que rotar y escalar sea alrededor de ella
                glm::vec3 mn, mx;
                o->cajaMundo(mn, mx);
                glm::vec3 centro = (mn + mx) * 0.5f;
                o->posicion = centro;
                o->base = glm::translate(glm::mat4(1.0f), -centro) * global;
                o->techo = mn.y > alturaTecho;
                destino->push_back(o);
                triangulos += malla->numTriangulos();
            }
        }
        for (size_t i = 0; i < nodo->children_count; i++) recorrer(nodo->children[i], global);
    }

public:
    int triangulos;

    Modelo() {
        datos = NULL;
        porDefecto = new Material("sin material");
        triangulos = 0;
    }

    ~Modelo() {
        for (Material* m : materiales) delete m;
        delete porDefecto;
    }

    Material* buscarMaterial(const string& nombre) {
        for (Material* m : materiales) if (m->nombre == nombre) return m;
        return NULL;
    }
    vector<Material*>& getMateriales() { return materiales; }

    // raiz: transformacion de todo el modelo (escala a metros, ubicacion)
    bool cargar(const string& ruta, const glm::mat4& raiz, vector<Objeto*>& objetos, float alturaTecho) {
        cgltf_options op = {};
        if (cgltf_parse_file(&op, ruta.c_str(), &datos) != cgltf_result_success) {
            cout << "No se pudo leer " << ruta << endl;
            return false;
        }
        if (cgltf_load_buffers(&op, datos, ruta.c_str()) != cgltf_result_success) {
            cout << "No se pudieron leer los datos binarios de " << ruta << endl;
            cgltf_free(datos);
            return false;
        }
        carpeta = ruta.substr(0, ruta.find_last_of("/\\") + 1);
        destino = &objetos;
        this->alturaTecho = alturaTecho;

        cargarMateriales();
        cgltf_scene* escena = datos->scene ? datos->scene : &datos->scenes[0];
        for (size_t i = 0; i < escena->nodes_count; i++) recorrer(escena->nodes[i], raiz);

        cgltf_free(datos);
        datos = NULL;
        return true;
    }
};

#endif

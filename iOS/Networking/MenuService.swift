//
//  MenuService.swift
//  Hall and menu reads. Live calls go through Backend; previews can use the mock.
//
//  GET /api/halls/
//  GET /api/halls/{id}/menu/?meal=lunch
//
import Foundation

protocol MenuService {
    func fetchHalls() async throws -> [DiningHall]
    func fetchMenu(hallID: Int, meal: MealPeriod) async throws -> [Dish]
}

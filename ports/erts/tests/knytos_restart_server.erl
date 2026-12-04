%% SPDX-License-Identifier: Apache-2.0
-module(knytos_restart_server).
-behaviour(gen_server).
-export([start_link/1, init/1, handle_call/3, handle_cast/2, handle_info/2,
         terminate/2, code_change/3]).

start_link(Observer) -> gen_server:start_link(?MODULE, Observer, []).
init(Observer) ->
    Observer ! {restart_child_started, self()},
    {ok, 0}.

handle_call({prepare, Binary}, _From, _State) ->
    put(retained_binary, Binary),
    Timer = erlang:send_after(60000, self(), unused_timer),
    {reply, {byte_size(Binary), Timer}, Binary};
handle_call(get, _From, State) -> {reply, State, State}.

handle_cast(_Message, State) -> {noreply, State}.
handle_info(_Message, State) -> {noreply, State}.
terminate(_Reason, _State) -> ok.
code_change(_Old, State, _Extra) -> {ok, State}.
